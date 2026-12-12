"""Human-readable provenance and confirmation status for target boxes."""
NAMES = {"local":"本地","api":"懂鸟","manual":"手动"}


def target_sources(target):
    sources = set(target.get("sources",[]))
    if target.get("origin") in NAMES:
        sources.add(target["origin"])
    if target.get("score") is not None:
        sources.add("local")
    if target.get("suggestions"):
        sources.add("api")
    return [source for source in NAMES if source in sources]


def source_caption(target):
    return "＋".join(NAMES[s] for s in target_sources(target)) or "历史框"
