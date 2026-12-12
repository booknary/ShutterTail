"""Explicit selection, persistent jobs, cache and serial submission budgets."""
from dataclasses import dataclass
from hashlib import sha256
from threading import Event
import time
from bird_api import ApiError, SubmissionUncertain
from bird_images import UploadImage, load_image, prepare_upload, source_digest


@dataclass
class PlannedImage:
    group: str
    name: str
    crop: bool
    upload: UploadImage
    job: dict
    cached: bool
    fingerprint: str = ""


def plan_images(store, crops=None, progress=lambda message: None, prepared=lambda plans: None, pause=None):
    plans = []
    for group in store.active():
        if not group["checked"] or (crops is not None and group["id"] not in crops):
            continue
        progress("准备上传清单：" + group["name"])
        if pause and pause.is_set():
            break
        fingerprint = source_digest(group)
        regions = crops[group["id"]] if crops is not None else [None]
        with load_image(group) as image:
            uploads = [prepare_upload(image, region) for region in regions]
        if source_digest(group) != fingerprint:
            raise ValueError("准备期间照片已变化，请重新生成上传清单")
        for region, upload in zip(regions, uploads):
            identity = sha256((group["id"] + upload.key).encode()).hexdigest()
            job = store.job(identity)
            if not job:
                job = dict(id=identity, group=group["id"], name=group["name"], key=upload.key,
                           crop=region is not None, region=upload.region, size=upload.size,
                           status="queued", result_id=None, error="")
                store.save_job(job)
            elif job["status"] == "cancelled":
                job["status"] = "queued"
                store.save_job(job)
            plans.append(PlannedImage(group["id"], group["name"], region is not None, upload, job,
                                      store.cache(upload.key) is not None, fingerprint))
            prepared(plans)
    return plans


def summary(plans):
    return dict(groups=len({p.group for p in plans}), crops=sum(p.crop for p in plans),
                cached=sum(p.cached for p in plans),
                new=sum(not p.cached and p.job["status"] == "queued" for p in plans),
                pending=sum(p.job["status"] in {"pending", "timeout"} for p in plans),
                uncertain=sum(p.job["status"] in {"uncertain", "submitting", "error"} for p in plans))


class RecognitionRunner:
    def __init__(self, store, client=None, pause=None, notify=lambda message: None, sleep=time.sleep):
        self.store, self.client = store, client
        self.pause = pause or Event()
        self.notify, self.sleep = notify, sleep

    def _poll(self, job, upload):
        if self.client is None:
            raise ValueError("查询已提交任务需要 API key")
        for attempt in range(5):
            self.notify(f"平台识别中：{job['name']} · 查询 {attempt + 1}/5")
            self.sleep(2)
            try:
                result = self.client.poll(job["result_id"])
                if result is None:
                    continue
                self.store.apply_result(job, upload, result)
                self.store.save_cache(job["key"], {"objects": result})
                job["status"], job["error"] = "done", ""
                self.store.save_job(job)
                self.notify(f"识别完成：{job['name']} · {len(result)} 个目标")
                return
            except (ApiError, ValueError) as exc:
                if isinstance(exc, ApiError) and exc.code in {1005, 1006, 1007}:
                    self.pause.set()
                job["status"], job["error"] = "timeout", str(exc)
                self.store.save_job(job)
                self.notify(f"查询暂停：{job['name']} · 已保留任务 ID")
                return
        job["status"] = "timeout"
        self.store.save_job(job)
        self.notify(f"查询超时：{job['name']} · 可继续查询，禁止重传")

    def run(self, plans, budget=None):
        # Older callers may still provide a budget; the desktop submits the confirmed list.
        if budget is not None and (type(budget) is not int or budget < 1):
            raise ValueError("新增提交预算必须为正整数")
        submitted, reused, deferred = 0, 0, 0
        remaining = None
        if any(not p.cached and p.job["status"] == "queued" for p in plans):
            if self.client is None:
                raise ValueError("新增提交需要 API key")
            self.notify("正在确认平台剩余额度…")
            quota = self.client.quota()
            remaining = quota["remaining"] if quota.get("total") != -1 else None
        for index, plan in enumerate(plans, 1):
            job = self.store.job(plan.job["id"])
            # Query accepted IDs irrespective of later checkbox changes.
            if job["status"] in {"pending", "timeout"}:
                self._poll(job, plan.upload)
                continue
            group = self.store.get(plan.group)
            if not group["checked"] or not group.get("active") or job["status"] == "cancelled":
                continue
            cached = self.store.cache(plan.upload.key)
            if cached is not None:
                self.store.apply_result(job, plan.upload, cached["objects"])
                job["status"] = "done"
                self.store.save_job(job)
                reused += 1
                self.notify("复用缓存：" + plan.name)
                continue
            if job["status"] != "queued":
                self.notify("未重传已有或不确定任务：" + plan.name)
                continue
            if self.pause.is_set() or (budget is not None and submitted >= budget) or (remaining is not None and remaining <= 0):
                deferred += 1
                continue
            self.notify(f"核验照片 {index}/{len(plans)}：{plan.name}")
            # Full-file hashes catch same-size edits even when modification times are preserved.
            if plan.fingerprint:
                if source_digest(group) != plan.fingerprint:
                    raise ValueError("照片已变化，请重新生成上传清单")
                fresh = plan.upload
            else:
                with load_image(group) as image:
                    fresh = prepare_upload(image, plan.upload.region if plan.crop else None)
            if fresh.key != plan.upload.key:
                raise ValueError("照片或识别区域已变化，请重新生成上传清单")
            with self.store.lock:
                if not self.store.get(plan.group)["checked"] or self.pause.is_set():
                    continue
                job = self.store.job(job["id"])
                if job["status"] != "queued":
                    continue
                job["status"] = "submitting"
                self.store.save_job(job)
            submitted += 1
            if remaining is not None:
                remaining -= 1
            self.notify(f"正在提交 {index}/{len(plans)}：{plan.name}")
            try:
                job["result_id"] = self.client.submit(fresh.data)
                job["status"] = "pending"
                self.store.save_job(job)
                self.notify(f"提交成功，平台已受理：{plan.name}")
                self._poll(job, fresh)
            except SubmissionUncertain as exc:
                job["status"], job["error"] = "uncertain", str(exc)
                self.store.save_job(job)
                self.pause.set()
                self.notify("提交状态不确定，已停止新增提交；请在平台核查")
            except ApiError as exc:
                job["status"], job["error"] = "error", str(exc)
                self.store.save_job(job)
                self.pause.set()
                self.notify(str(exc))
        statuses = [self.store.job(p.job['id'])['status'] for p in plans]
        return dict(submitted=submitted, cached=reused, deferred=deferred,
                    stop_reason='paused' if self.pause.is_set() else 'quota' if deferred and remaining == 0 else '',
                    completed=statuses.count('done'), pending=sum(s in {'pending', 'timeout'} for s in statuses),
                    failed=statuses.count('error'), uncertain=sum(s in {'uncertain', 'submitting'} for s in statuses))

    def resume_queries(self):
        for job in self.store.jobs():
            if job["status"] in {"pending", "timeout"} and job.get("result_id"):
                upload = UploadImage(b"", tuple(job["size"]), job["region"], job["key"])
                self._poll(job, upload)
