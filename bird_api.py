"""Dongniao v2 protocol. No automatic POST retries or credential persistence."""
from __future__ import annotations
import math
import requests

ENDPOINT = "https://ai.open.hhodata.com/api/v2/dongniao"


class ApiError(RuntimeError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class SubmissionUncertain(ApiError):
    pass


class DongniaoClient:
    def __init__(self, key: str, session=None):
        if not key.strip():
            raise ValueError("云端识别需要 API key；手动标注不需要")
        self._key = key.strip()
        self.session = session or requests.Session()

    def _request(self, data, jpeg=None):
        kwargs = dict(headers={"api_key": self._key}, data=data, timeout=(15, 60), allow_redirects=False)
        if jpeg is not None:
            kwargs["files"] = {"image": ("bird.jpg", jpeg, "image/jpeg")}
        try:
            response = self.session.post(ENDPOINT, **kwargs)
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            error = SubmissionUncertain if jpeg is not None else ApiError
            # Server text and exception strings can contain request credentials.
            raise error(-1, "提交状态不确定，禁止自动重传" if jpeg is not None else "查询失败，请稍后继续查询") from None
        if not isinstance(payload, list) or len(payload) != 2 or not isinstance(payload[0], int):
            error = SubmissionUncertain if jpeg is not None else ApiError
            raise error(-1, "接口响应格式异常；如已上传，不会自动重传")
        return payload

    @staticmethod
    def _error(code):
        messages = {1001:"图片大小不符合要求", 1002:"图片格式或尺寸不符合要求", 1003:"请求设备信息无效",
                    1004:"识别类别无效", 1005:"API key 无效或停用", 1006:"IP 不在允许列表",
                    1007:"平台限流或额度耗尽，已停止新增提交", 1009:"地区参数无效", 1011:"结果不在指定地区"}
        return ApiError(code, messages.get(code, f"平台返回错误码 {code}"))

    def quota(self):
        code, value = self._request({"quota": "1"})
        if code != 1000:
            raise self._error(code)
        quota = value.get("image", value) if isinstance(value, dict) else None
        if not isinstance(quota, dict) or "remaining" not in quota:
            raise ApiError(-1, "平台未返回图片剩余额度")
        return {field: int(quota[field]) for field in ("total", "used", "remaining") if field in quota}

    def submit(self, data):
        code, result_id = self._request({"upload": "1", "class": "B"}, data)
        if code != 1000:
            raise self._error(code)
        if not isinstance(result_id, (str, int)) or not str(result_id):
            raise SubmissionUncertain(-1, "上传响应缺少任务 ID，禁止自动重传")
        return str(result_id)

    def poll(self, result_id):
        code, value = self._request({"resultid": result_id})
        if code == 1001 and str(value) == result_id:
            return None
        if code in {1008, 1010}:
            return []
        if code != 1000:
            raise self._error(code)
        if not isinstance(value, list):
            raise ApiError(-1, "结果不是目标列表")
        objects = []
        for target in value:
            if not isinstance(target, dict) or not isinstance(target.get("box"), list) or len(target["box"]) != 4:
                raise ApiError(-1, "结果目标缺少有效框")
            if not all(isinstance(n, (int, float)) and math.isfinite(n) for n in target["box"]):
                raise ApiError(-1, "结果框坐标无效")
            candidates = []
            raw_candidates = target.get("list", [])
            if not isinstance(raw_candidates, list):
                raise ApiError(-1, "结果候选不是列表")
            for candidate in raw_candidates:
                if not isinstance(candidate, list) or len(candidate) < 4:
                    raise ApiError(-1, "结果候选格式无效")
                try:
                    confidence = float(candidate[0])
                except (ValueError, TypeError):
                    raise ApiError(-1, "候选置信度格式无效") from None
                if not math.isfinite(confidence) or not 0 <= confidence <= 100:
                    raise ApiError(-1, "候选置信度无效")
                candidates.append(dict(confidence=confidence, name=str(candidate[1]),
                                       species_id=candidate[2], category=str(candidate[3])))
            objects.append(dict(box=target["box"], candidates=candidates))
        return objects
