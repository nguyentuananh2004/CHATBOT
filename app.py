import os
import logging
from flask import Flask, request, jsonify
import requests
from searcher import DocumentSearcher

# ============================================================
#  CẤU HÌNH
# ============================================================

# Cách 1: Đặt trực tiếp ở đây (KHÔNG khuyến khích cho production)
# Cách 2: Đặt trong biến môi trường hoặc file .env (khuyến khích)
PAGE_ACCESS_TOKEN = os.environ.get("PAGE_ACCESS_TOKEN", "EAAUv4eNbCOABRqoGUdy2xMU5zMYccjHF1xmeeaZBe4H9B1I9YJXtA3scKflskmXQGMxBWnHGZAupRifKRsKI4qZADr2u7ZAqjvZAuX5ACK0VyzcZA0flWPCTVFPABGL5lTQMYeYZBtvjGXZCweXDX4jRQQqZB5V8kFvmsDC8A4ZCphNlF5JfmJLZBuUjFkEy66STQkDQLSSueEMGQZDZD")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "chatbot_noithat_nhom2")

# Facebook Graph API version
FB_API_VERSION = "v21.0"
FB_API_URL = f"https://graph.facebook.com/{FB_API_VERSION}/me/messages"

# Khởi tạo bộ tìm kiếm dữ liệu mẫu
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data mẫu")
searcher = DocumentSearcher(DATA_DIR)

# ============================================================
#  KHỞI TẠO APP
# ============================================================

app = Flask(__name__)

# Cấu hình logging thay vì dùng print()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


# ============================================================
#  WEBHOOK ENDPOINT
# ============================================================

@app.route('/webhook', methods=['GET'])
def webhook_verify():
    """
    Xác thực Webhook với Facebook.
    Facebook sẽ gửi GET request kèm hub.verify_token và hub.challenge.
    Nếu token khớp → trả về challenge để xác nhận.
    """
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        logger.info("✅ Webhook đã được xác thực thành công!")
        return challenge, 200

    logger.warning("❌ Xác thực webhook thất bại. Token không khớp.")
    return "Xác thực thất bại", 403


@app.route('/webhook', methods=['POST'])
def webhook_handle():
    """
    Nhận và xử lý tin nhắn từ Facebook Messenger.
    Luôn trả về 200 OK ngay lập tức để tránh Facebook gửi lại (retry).
    """
    data = request.get_json()

    # Kiểm tra đây có phải event từ Page không
    if data.get("object") != "page":
        logger.warning("⚠️ Nhận được event không phải từ Page: %s", data.get("object"))
        return "NOT_PAGE_EVENT", 404

    try:
        for entry in data.get("entry", []):
            for event in entry.get("messaging", []):
                sender_id = event["sender"]["id"]

                # --- Bỏ qua tin nhắn echo (do chính Page gửi đi) ---
                if event.get("message", {}).get("is_echo"):
                    logger.info("🔁 Bỏ qua echo message từ Page.")
                    continue

                # --- Xử lý tin nhắn TEXT ---
                if "message" in event and "text" in event["message"]:
                    message_text = event["message"]["text"]
                    logger.info("📩 Tin nhắn từ [%s]: '%s'", sender_id, message_text)

                    # Hiển thị typing indicator
                    send_typing_action(sender_id, "typing_on")

                    # Tạo câu trả lời
                    reply = generate_reply(message_text)

                    # Gửi phản hồi
                    send_message(sender_id, reply)

                    # Tắt typing indicator
                    send_typing_action(sender_id, "typing_off")

                # --- Xử lý ATTACHMENT (ảnh, file, sticker...) ---
                elif "message" in event and "attachments" in event["message"]:
                    logger.info("📎 Nhận được attachment từ [%s]", sender_id)
                    send_message(sender_id, "Tôi đã nhận được file/ảnh của bạn! 📎")

                # --- Xử lý POSTBACK (khi user nhấn nút) ---
                elif "postback" in event:
                    postback_payload = event["postback"]["payload"]
                    logger.info("🔘 Postback từ [%s]: '%s'", sender_id, postback_payload)
                    send_message(sender_id, f"Bạn đã chọn: {postback_payload}")

    except Exception as e:
        logger.error("🔥 Lỗi khi xử lý webhook payload: %s", e, exc_info=True)

    return "EVENT_RECEIVED", 200


# ============================================================
#  XỬ LÝ TIN NHẮN (CHATBOT LOGIC)
# ============================================================

def generate_reply(message_text):
    """
    Tạo câu trả lời dựa trên tin nhắn nhận được.
    Tìm kiếm thông tin từ thư mục 'data mẫu' bằng TF-IDF và độ tương đồng Cosine.
    """
    text = message_text.strip().lower()

    # --- Kịch bản trả lời đơn giản ---
    if text in ["hi", "hello", "xin chào", "chào"]:
        return "Xin chào! 👋 Tôi là chatbot hỗ trợ thông tin nội thất. Tôi có thể giúp gì cho bạn?"

    elif text in ["help", "trợ giúp", "giúp đỡ"]:
        return (
            "📋 Tôi hỗ trợ giải đáp nhanh các thông tin sau:\n"
            "• Bảng giá thi công tủ bếp, tủ quần áo, giường ngủ...\n"
            "• Kiến thức về vật liệu (MDF lõi xanh, MFC, gỗ nhựa Picomat, Plywood...)\n"
            "• Tiêu chuẩn kích thước thiết kế (tủ bếp, tủ áo, kệ tivi...)\n"
            "Hãy đặt câu hỏi trực tiếp, tôi sẽ tìm câu trả lời cho bạn!"
        )

    elif text in ["info", "thông tin"]:
        return "🤖 Tôi là Chatbot tự động rà soát dữ liệu mẫu, được xây dựng bằng Python + Flask."

    # --- Rà soát thông tin từ dữ liệu mẫu ---
    matched_content, score, source = searcher.search(message_text, threshold=0.15)
    if matched_content:
        return f"{matched_content}\n\n💡 (Thông tin từ tài liệu: {source})"

    # --- Mặc định nếu không tìm thấy thông tin ---
    return (
        f"Xin lỗi, tôi chưa tìm thấy thông tin phù hợp về \"{message_text}\" trong kho dữ liệu của cửa hàng. "
        "Bạn có thể đặt câu hỏi chi tiết hơn hoặc liên hệ trực tiếp nhân viên tư vấn để được hỗ trợ nhé! 🤝"
    )


# ============================================================
#  GỬI TIN NHẮN QUA FACEBOOK API
# ============================================================

def send_message(recipient_id, text):
    """
    Gửi tin nhắn text về cho user thông qua Facebook Send API.
    """
    payload = {
        "recipient": {"id": recipient_id},
        "message": {"text": text},
        "messaging_type": "RESPONSE"
    }
    _call_fb_api(payload, action="gửi tin nhắn")


def send_typing_action(recipient_id, action):
    """
    Gửi sender action (typing_on, typing_off, mark_seen).
    Hiển thị trạng thái 'đang nhập...' cho user.
    """
    payload = {
        "recipient": {"id": recipient_id},
        "sender_action": action
    }
    _call_fb_api(payload, action=f"sender_action:{action}")


def _call_fb_api(payload, action="API call"):
    """
    Gọi Facebook Graph API với payload cho trước.
    Hàm nội bộ dùng chung cho send_message và send_typing_action.
    """
    params = {"access_token": PAGE_ACCESS_TOKEN}
    headers = {"Content-Type": "application/json"}

    try:
        response = requests.post(
            FB_API_URL,
            params=params,
            json=payload,
            headers=headers,
            timeout=10
        )

        if response.status_code == 200:
            logger.info("✅ %s thành công!", action)
        else:
            logger.error(
                "❌ %s thất bại [%d]: %s",
                action, response.status_code, response.text
            )
    except requests.exceptions.RequestException as e:
        logger.error("🔥 Lỗi kết nối khi %s: %s", action, e)


# ============================================================
#  HEALTH CHECK ENDPOINT
# ============================================================

@app.route('/', methods=['GET'])
def health_check():
    """Endpoint kiểm tra server đang chạy."""
    return jsonify({
        "status": "running",
        "message": "Facebook Messenger Chatbot is alive! 🤖"
    }), 200


# ============================================================
#  CHẠY SERVER
# ============================================================

if __name__ == '__main__':
    logger.info("🚀 Khởi động Chatbot server tại http://localhost:5000")
    logger.info("📌 Webhook URL: http://localhost:5000/webhook")
    logger.info("💡 Dùng ngrok để expose ra internet: ngrok http 5000")
    app.run(host="0.0.0.0", port=5000, debug=True)