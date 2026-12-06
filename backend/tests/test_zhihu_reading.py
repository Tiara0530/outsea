from app.zhihu_reading import checked_selections


def test_readings_require_excerpt_evidence_and_skip_launch_announcements():
    sources = [
        {"title": "某集团推出基于芯片的门锁方案", "excerpt": "提供待机功耗测试记录"},
        {"title": "平台对比测试", "excerpt": "仅在低温样机上测过"},
        {"title": "门锁项目复盘", "excerpt": "仅在低温样机上测过"},
    ]
    shared = {"url": "https://zhuanlan.zhihu.com/p/1", "provider": "official"}
    selections = [
        {"source": i, "topic": "engineering", "scope": "category", "reason": "核对测试条件",
         "question": "能提供同温度下的记录吗？", "evidence": quote}
        for i, quote in enumerate(["提供待机功耗测试记录", "平台对比测试", "仅在低温样机上测过"])
    ]
    readings = checked_selections([shared | source for source in sources], {"selections": selections})
    assert [article["title"] for article in readings] == ["门锁项目复盘"]
