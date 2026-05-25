import unittest
from unittest.mock import patch, MagicMock
import json
import sys
import os

# Thêm đường dẫn thư mục hiện tại vào sys.path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import app, searcher

class ChatbotTestCase(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True

    @patch('app.requests.post')
    def test_webhook_verify_success(self, mock_post):
        """Kiểm tra xác thực Webhook với token đúng"""
        # Giả lập Verify Token trong ứng dụng
        with patch('app.VERIFY_TOKEN', 'test_token'):
            response = self.app.get('/webhook?hub.mode=subscribe&hub.verify_token=test_token&hub.challenge=challenge_code')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data.decode('utf-8'), 'challenge_code')

    def test_webhook_verify_fail(self):
        """Kiểm tra xác thực Webhook với token sai"""
        response = self.app.get('/webhook?hub.mode=subscribe&hub.verify_token=wrong_token&hub.challenge=challenge_code')
        self.assertEqual(response.status_code, 403)

    @patch('app.requests.post')
    def test_webhook_message_handling(self, mock_post):
        """Kiểm tra xử lý tin nhắn từ Facebook và gọi API gửi câu trả lời"""
        # Cấu hình mock cho Facebook API response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_post.return_value = mock_response

        # Payload giả lập từ Facebook khi người dùng gửi tin nhắn
        payload = {
            "object": "page",
            "entry": [
                {
                    "messaging": [
                        {
                            "sender": {"id": "12345"},
                            "message": {
                                "text": "Giá tủ bếp melamine là bao nhiêu?"
                            }
                        }
                    ]
                }
            ]
        }

        # Gửi request POST tới /webhook
        response = self.app.post(
            '/webhook',
            data=json.dumps(payload),
            content_type='application/json'
        )

        # Kiểm tra webhook trả về 200 OK
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data.decode('utf-8'), 'EVENT_RECEIVED')

        # Kiểm tra mock_post được gọi để gửi tin nhắn phản hồi
        self.assertTrue(mock_post.called)
        
        # Tìm cuộc gọi có chứa payload gửi tin nhắn ('message')
        sent_json = None
        for call in mock_post.call_args_list:
            kwargs = call[1]
            if 'json' in kwargs and 'message' in kwargs['json']:
                sent_json = kwargs['json']
                break
        
        self.assertIsNotNone(sent_json, "Không tìm thấy API call gửi tin nhắn!")
        
        # Kiểm tra người nhận và nội dung chứa thông tin về Melamine
        self.assertEqual(sent_json['recipient']['id'], '12345')
        self.assertIn("Melamine", sent_json['message']['text'])
        self.assertIn("Đơn giá:", sent_json['message']['text'])
        print("\n=== Tin nhắn phản hồi giả lập ===")
        print(sent_json['message']['text'])
        print("=================================")

if __name__ == '__main__':
    unittest.main()
