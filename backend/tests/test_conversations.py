"""私信：会话生成、消息收发、未读数、已读与权限。"""

from __future__ import annotations

DEFAULT_IDS = ["S001", "S002", "S005"]


def _create_connection(client):
    body = client.post(
        "/api/v1/connections",
        json={"demandId": "D001", "supplyIds": DEFAULT_IDS, "skippedCategories": []},
    ).json()
    assert body["code"] == 0, body
    return body["data"]


def _conversation_for(client, supplier_id: str) -> dict:
    conversations = client.get("/api/v1/conversations").json()["data"]
    return next(item for item in conversations if item["supplierId"] == supplier_id)


def test_connection_creates_one_conversation_per_supplier(buyer):
    connection = _create_connection(buyer)
    conversations = buyer.get("/api/v1/conversations").json()["data"]

    assert {item["supplierId"] for item in conversations} == {"a", "b", "e"}
    assert {item["connectionId"] for item in conversations} == {connection["id"]}
    assert all(item["unreadCount"] == 0 for item in conversations)
    assert all(item["lastMessage"] is None for item in conversations)

    categories = {item["supplierId"]: item["categories"] for item in conversations}
    assert categories["a"] == ["主板"]
    assert categories["b"] == ["显卡"]
    assert categories["e"] == ["内存"]


def test_supplier_sees_only_own_conversation(login_as, buyer):
    _create_connection(buyer)
    supplier_a = login_as("a")
    conversations = supplier_a.get("/api/v1/conversations").json()["data"]
    assert len(conversations) == 1
    assert conversations[0]["supplierId"] == "a"
    assert conversations[0]["buyerId"] == "jia"


def test_messaging_unread_and_read_flow(login_as, buyer):
    _create_connection(buyer)
    conversation = _conversation_for(buyer, "a")
    cid = conversation["id"]

    sent = buyer.post(f"/api/v1/conversations/{cid}/messages", json={"text": "你好，交期能提前吗？"})
    body = sent.json()
    assert body["code"] == 0
    assert body["data"]["senderId"] == "jia"
    assert body["data"]["seq"] == 1
    assert body["data"]["text"] == "你好，交期能提前吗？"

    supplier_a = login_as("a")
    messages = supplier_a.get(f"/api/v1/conversations/{cid}/messages").json()["data"]
    assert messages["messages"][0]["text"] == "你好，交期能提前吗？"
    assert messages["nextAfter"] == 1

    # 接收方未读 +1，发送方未读不变
    assert _conversation_for(supplier_a, "a")["unreadCount"] == 1
    assert _conversation_for(buyer, "a")["unreadCount"] == 0

    reply = supplier_a.post(f"/api/v1/conversations/{cid}/messages", json={"text": "可以提前到 8 天"})
    assert reply.json()["data"]["seq"] == 2

    # 增量拉取：after=1 只拿新消息
    incremental = buyer.get(
        f"/api/v1/conversations/{cid}/messages", params={"after": 1}
    ).json()["data"]
    assert [item["seq"] for item in incremental["messages"]] == [2]
    assert incremental["nextAfter"] == 2

    # 买家收到回复后未读 +1，标记已读后归零
    buyer_conversation = _conversation_for(buyer, "a")
    assert buyer_conversation["unreadCount"] == 1
    read = buyer.post(f"/api/v1/conversations/{cid}/read").json()
    assert read["code"] == 0
    assert read["data"]["unreadCount"] == 0
    assert _conversation_for(buyer, "a")["unreadCount"] == 0


def test_messages_pagination_limit(buyer):
    _create_connection(buyer)
    cid = _conversation_for(buyer, "a")["id"]
    for index in range(5):
        buyer.post(f"/api/v1/conversations/{cid}/messages", json={"text": f"m{index}"})

    page = buyer.get(
        f"/api/v1/conversations/{cid}/messages", params={"limit": 2}
    ).json()["data"]
    assert [item["seq"] for item in page["messages"]] == [1, 2]
    assert page["nextAfter"] == 2


def test_non_participant_cannot_read_or_write(login_as, buyer):
    _create_connection(buyer)
    cid = _conversation_for(buyer, "a")["id"]

    supplier_c = login_as("c")
    assert supplier_c.get(f"/api/v1/conversations/{cid}/messages").json()["code"] == 40301
    assert (
        supplier_c.post(
            f"/api/v1/conversations/{cid}/messages", json={"text": "hi"}
        ).json()["code"]
        == 40301
    )
    assert supplier_c.post(f"/api/v1/conversations/{cid}/read").json()["code"] == 40301


def test_empty_message_is_rejected(buyer):
    _create_connection(buyer)
    cid = _conversation_for(buyer, "a")["id"]
    response = buyer.post(f"/api/v1/conversations/{cid}/messages", json={"text": "   "})
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 40001


def test_conversations_require_login(client):
    assert client.get("/api/v1/conversations").json()["code"] == 40101


def test_read_acknowledges_only_loaded_messages(login_as, buyer):
    _create_connection(buyer)
    cid = _conversation_for(buyer, "a")["id"]
    supplier = login_as("a")
    for text in ["已加载", "稍后抵达"]:
        buyer.post(f"/api/v1/conversations/{cid}/messages", json={"text": text})

    def read(seq):
        return supplier.post(f"/api/v1/conversations/{cid}/read", params={"through": seq}).json()["data"]

    assert read(1) == {"conversationId": cid, "lastReadSeq": 1, "unreadCount": 1}
    assert read(0)["lastReadSeq"] == 1
    assert read(99) == {"conversationId": cid, "lastReadSeq": 2, "unreadCount": 0}
