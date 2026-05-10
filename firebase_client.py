import requests

API_KEY = "AIzaSyDafBvycO9hL7baCVwzFEZrpf3pw8yypGM"

# ===== REGISTER =====
def firebase_register(email, password):
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={API_KEY}"

    payload = {
        "email": email,
        "password": password,
        "returnSecureToken": True
    }

    r = requests.post(url, json=payload)
    data = r.json()

    if "error" in data:
        raise Exception(data["error"]["message"])

    return data  # chứa idToken, localId, email


# ===== LOGIN =====
def firebase_login(email, password):
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={API_KEY}"

    payload = {
        "email": email,
        "password": password,
        "returnSecureToken": True
    }

    r = requests.post(url, json=payload)
    data = r.json()

    if "error" in data:
        raise Exception(data["error"]["message"])

    return data


# ===== CHANGE PASSWORD =====
def firebase_change_password(email, old_password, new_password, id_token):
    """
    Đổi mật khẩu bằng idToken.
    Trước tiên xác thực với mật khẩu cũ, sau đó gửi mật khẩu mới.
    """
    # Bước 1: Xác thực lại với mật khẩu cũ để đảm bảo quyền
    try:
        firebase_login(email, old_password)
    except Exception as e:
        raise Exception("Mật khẩu hiện tại không đúng!")
    
    # Bước 2: Gửi yêu cầu đổi mật khẩu
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:update?key={API_KEY}"
    
    payload = {
        "idToken": id_token,
        "password": new_password,
        "returnSecureToken": True
    }
    
    r = requests.post(url, json=payload)
    data = r.json()
    
    if "error" in data:
        raise Exception(data["error"]["message"])
    
    return data
