import hashlib
import json
import os
import secrets
import uuid
import boto3
from boto3.dynamodb.conditions import Key
from solver import generate_draw, repair_dropout

TABLE_NAME = os.environ.get("TABLE_NAME", "WinterSantaTable")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)
client = boto3.client("dynamodb")


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def response(status, body):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        },
        "body": json.dumps(body),
    }


def create_group(body):
    group_id = str(uuid.uuid4())[:8]
    name = body["name"]
    budget = body.get("budget", "₹500")
    participants = body["participants"]
    exclusions = body.get("exclusions", [])

    table.put_item(Item={
        "PK": f"GROUP#{group_id}",
        "SK": "META",
        "name": name,
        "budget": budget,
        "exclusions": exclusions,
        "status": "CREATED",
    })

    links = []
    for p in participants:
        p_name = p["name"]
        wishlist = p.get("wishlist", "")
        raw_token = secrets.token_urlsafe(16)
        t_hash = hash_token(raw_token)

        table.put_item(Item={
            "PK": f"GROUP#{group_id}",
            "SK": f"USER#{p_name}",
            "name": p_name,
            "wishlist": wishlist,
            "token_hash": t_hash,
            "active": True,
        })
        table.put_item(Item={
            "PK": f"TOKEN#{t_hash}",
            "SK": "META",
            "group_id": group_id,
            "user_name": p_name,
        })
        links.append({"name": p_name, "token": raw_token})

    return response(201, {"group_id": group_id, "links": links})


def run_draw(group_id):
    res = table.query(KeyConditionExpression=Key("PK").eq(f"GROUP#{group_id}"))
    items = res["Items"]

    meta = next(i for i in items if i["SK"] == "META")
    users = [i["name"] for i in items if i["SK"].startswith("USER#") and i.get("active", True)]
    exclusions = [tuple(e) for e in meta.get("exclusions", [])]

    matches = generate_draw(users, exclusions)

    tx_items = []
    for giver, receiver in matches.items():
        tx_items.append({
            "Put": {
                "TableName": TABLE_NAME,
                "Item": {
                    "PK": {"S": f"GROUP#{group_id}"},
                    "SK": {"S": f"ASSIGN#{giver}"},
                    "giver": {"S": giver},
                    "receiver": {"S": receiver},
                },
            }
        })

    client.transact_write_items(TransactItems=tx_items)
    table.update_item(
        Key={"PK": f"GROUP#{group_id}", "SK": "META"},
        UpdateExpression="SET #s = :s",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "DRAWN"},
    )
    return response(200, {"status": "DRAWN", "count": len(matches)})


def get_match(token):
    t_hash = hash_token(token)
    lookup = table.get_item(Key={"PK": f"TOKEN#{t_hash}", "SK": "META"}).get("Item")
    if not lookup:
        return response(404, {"error": "Invalid link"})

    group_id = lookup["group_id"]
    user_name = lookup["user_name"]

    meta = table.get_item(Key={"PK": f"GROUP#{group_id}", "SK": "META"}).get("Item")
    assign = table.get_item(Key={"PK": f"GROUP#{group_id}", "SK": f"ASSIGN#{user_name}"}).get("Item")
    if not assign:
        return response(200, {"group": meta["name"], "budget": meta["budget"], "giver": user_name, "match": None})

    receiver_name = assign["receiver"]
    receiver = table.get_item(Key={"PK": f"GROUP#{group_id}", "SK": f"USER#{receiver_name}"}).get("Item")

    return response(200, {
        "group": meta["name"],
        "budget": meta["budget"],
        "giver": user_name,
        "match": receiver_name,
        "wishlist": receiver.get("wishlist", ""),
    })


def handle_dropout(group_id, body):
    dropped = body["name"]
    res = table.query(KeyConditionExpression=Key("PK").eq(f"GROUP#{group_id}"))
    items = res["Items"]

    meta = next(i for i in items if i["SK"] == "META")
    exclusions = [tuple(e) for e in meta.get("exclusions", [])]
    current_matches = {i["giver"]: i["receiver"] for i in items if i["SK"].startswith("ASSIGN#")}

    updated, mode, changed = repair_dropout(current_matches, dropped, exclusions)

    tx_items = [
        {
            "Delete": {
                "TableName": TABLE_NAME,
                "Key": {
                    "PK": {"S": f"GROUP#{group_id}"},
                    "SK": {"S": f"ASSIGN#{dropped}"},
                },
            }
        }
    ]
    for giver in changed:
        tx_items.append({
            "Put": {
                "TableName": TABLE_NAME,
                "Item": {
                    "PK": {"S": f"GROUP#{group_id}"},
                    "SK": {"S": f"ASSIGN#{giver}"},
                    "giver": {"S": giver},
                    "receiver": {"S": updated[giver]},
                },
            }
        })

    client.transact_write_items(TransactItems=tx_items)
    return response(200, {"dropped": dropped, "repair_mode": mode, "reassigned_count": len(changed)})


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "")
    if path.startswith("/default"):
        path = path[len("/default"):]

    if method == "OPTIONS":
        return response(200, {})

    try:
        body = json.loads(event.get("body") or "{}")
        if method == "POST" and path == "/groups":
            return create_group(body)
        if method == "POST" and path.startswith("/groups/") and path.endswith("/draw"):
            group_id = path.split("/")[2]
            return run_draw(group_id)
        if method == "POST" and path.startswith("/groups/") and path.endswith("/dropout"):
            group_id = path.split("/")[2]
            return handle_dropout(group_id, body)
        if method == "GET" and path.startswith("/match/"):
            token = path.split("/")[2]
            return get_match(token)
        return response(404, {"error": "Route not found"})
    except ValueError as e:
        return response(400, {"error": str(e)})
    except Exception as e:
        return response(500, {"error": str(e)})