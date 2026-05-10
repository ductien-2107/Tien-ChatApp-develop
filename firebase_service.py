import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime

cred = credentials.Certificate("chat-app-tcp-firebase-adminsdk-fbsvc-cfc8cc14f6.json")
firebase_admin.initialize_app(cred)

db = firestore.client()

def save_chat_message(sender, content, room, receiver, msg_type, timestamp, filename=None, filedata=None, filetype=None):
    data = {
        "sender": sender,
        "content": content,
        "room": room,
        "receiver": receiver,
        "type": msg_type,
        "timestamp": datetime.utcnow()
    }
    
    if filename:
        data["filename"] = filename
    if filedata:
        data["filedata"] = filedata
    if filetype:
        data["filetype"] = filetype
    
    db.collection("messages").add(data)


def load_room_history(room_name):
    messages_ref = db.collection("messages")
    query = messages_ref.where("room", "==", room_name).order_by("timestamp")
    docs = query.stream()

    messages = []
    for doc in docs:
        messages.append(doc.to_dict())

    return messages


def _delete_query_in_batches(query):
    docs = list(query.stream())
    if not docs:
        return 0

    deleted = 0
    batch = db.batch()
    batch_size = 0
    for doc in docs:
        batch.delete(doc.reference)
        batch_size += 1
        deleted += 1
        if batch_size >= 450:
            batch.commit()
            batch = db.batch()
            batch_size = 0

    if batch_size:
        batch.commit()
    return deleted


def delete_room_history(room_name):
    try:
        query = db.collection("messages").where("room", "==", room_name)
        return _delete_query_in_batches(query)
    except Exception as e:
        print("Error deleting room history:", e)
        return 0


def _conversation_doc_ref(kind, key):
    doc_id = f"{kind}:{key}"
    return db.collection("conversation_settings").document(doc_id)


def load_conversation_settings(kind, key):
    try:
        doc = _conversation_doc_ref(kind, key).get()
        if doc.exists:
            data = doc.to_dict() or {}
            return data
        return {}
    except Exception as e:
        print("Error loading conversation settings:", e)
        return {}


def save_conversation_settings(kind, key, settings):
    try:
        payload = dict(settings)
        payload["updated_at"] = datetime.utcnow()
        _conversation_doc_ref(kind, key).set(payload, merge=True)
    except Exception as e:
        print("Error saving conversation settings:", e)


def _unread_state_doc_ref(username):
    return db.collection("unread_state").document(username)


def load_unread_state(username):
    try:
        doc = _unread_state_doc_ref(username).get()
        if doc.exists:
            data = doc.to_dict() or {}
            data.setdefault("private", {})
            data.setdefault("rooms", {})
            return data
        return {"private": {}, "rooms": {}}
    except Exception as e:
        print("Error loading unread state:", e)
        return {"private": {}, "rooms": {}}


def save_unread_state(username, state):
    try:
        payload = {
            "private": dict(state.get("private", {})),
            "rooms": dict(state.get("rooms", {})),
            "updated_at": datetime.utcnow(),
        }
        _unread_state_doc_ref(username).set(payload, merge=True)
    except Exception as e:
        print("Error saving unread state:", e)

def save_private_message(user1, user2, sender, content, filename=None, filedata=None, filetype=None):
    try:
        chat_id = "_".join(sorted([user1, user2]))

        data = {
            "sender": sender,
            "content": content,
            "timestamp": datetime.utcnow(),
            "type": "chat"
        }
        
        if filename:
            data["filename"] = filename
        if filedata:
            data["filedata"] = filedata
        if filetype:
            data["filetype"] = filetype

        db.collection("private_chats") \
          .document(chat_id) \
          .collection("messages") \
          .add(data)
    except Exception as e:
        print("Error saving private message:", e)

def load_private_history(user1, user2):
    try:
        chat_id = "_".join(sorted([user1, user2]))

        docs = db.collection("private_chats") \
                 .document(chat_id) \
                 .collection("messages") \
                 .order_by("timestamp") \
                 .stream()

        return [doc.to_dict() for doc in docs]

    except Exception as e:
        print("Error loading private history:", e)
        return []


def delete_private_history(user1, user2):
    try:
        chat_id = "_".join(sorted([user1, user2]))
        messages_ref = db.collection("private_chats").document(chat_id).collection("messages")
        deleted = _delete_query_in_batches(messages_ref)
        try:
            db.collection("private_chats").document(chat_id).delete()
        except Exception:
            pass
        return deleted
    except Exception as e:
        print("Error deleting private history:", e)
        return 0


def _personal_nickname_doc_ref(username):
    """Get reference to personal nicknames doc for a user."""
    return db.collection("personal_nicknames").document(username)


def get_personal_nickname(username, contact):
    """Get personal nickname that username set for contact. Returns contact name if no nickname."""
    try:
        doc = _personal_nickname_doc_ref(username).get()
        if doc.exists:
            data = doc.to_dict() or {}
            return data.get(contact, contact)
        return contact
    except Exception as e:
        print(f"Error loading personal nickname for {username} -> {contact}:", e)
        return contact


def save_personal_nickname(username, contact, nickname):
    """Save personal nickname that username set for contact."""
    try:
        payload = {contact: nickname, "updated_at": datetime.utcnow()}
        _personal_nickname_doc_ref(username).set(payload, merge=True)
    except Exception as e:
        print(f"Error saving personal nickname for {username} -> {contact}:", e)


def _user_profile_doc_ref(username):
    return db.collection("user_profiles").document(username)


def get_user_profile(username):
    try:
        doc = _user_profile_doc_ref(username).get()
        if doc.exists:
            data = doc.to_dict() or {}
            return data
        return {}
    except Exception as e:
        print(f"Error loading user profile for {username}:", e)
        return {}


def save_user_profile(username, profile_data):
    try:
        payload = dict(profile_data)
        payload["updated_at"] = datetime.utcnow()
        _user_profile_doc_ref(username).set(payload, merge=True)
    except Exception as e:
        print(f"Error saving user profile for {username}:", e)