import os
import logging
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

logger = logging.getLogger(__name__)

def load_data_chunks(data_dir):
    """
    Đọc dữ liệu từ các file trong thư mục 'data mẫu' và phân tách thành các đoạn thông tin logic (chunks).
    """
    chunks = []
    
    # 1. Parse bang gia.txt
    bang_gia_path = os.path.join(data_dir, "bang gia.txt")
    if os.path.exists(bang_gia_path):
        current_category = ""
        try:
            with open(bang_gia_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    if line.startswith("#"):
                        current_category = line.lstrip("#").strip()
                    elif line.startswith("Sản phẩm:"):
                        # Trích xuất tên sản phẩm để boost
                        prod_name = ""
                        parts = line.split("|")
                        if len(parts) > 0 and "Sản phẩm:" in parts[0]:
                            prod_name = parts[0].replace("Sản phẩm:", "").strip()
                        
                        chunk_text = f"Bảng giá - {current_category}:\n{line}"
                        # Boost tên sản phẩm và tên danh mục bằng cách lặp lại
                        search_text = f"{prod_name} {prod_name} {current_category} {chunk_text}"
                        
                        chunks.append({
                            "source": "bang gia.txt",
                            "content": chunk_text,
                            "search_content": search_text
                        })
        except Exception as e:
            logger.error("Lỗi khi đọc file bang gia.txt: %s", e)
    
    # Helper to parse markdown files by ## sections
    def parse_markdown_file(file_path, file_name):
        if not os.path.exists(file_path):
            return
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            # Split by "\n## " to get sections
            sections = content.split("\n## ")
            main_title = ""
            first_section = sections[0].strip()
            if first_section.startswith("#"):
                lines = first_section.split("\n")
                main_title = lines[0].lstrip("#").strip()
            
            for sec in sections[1:]:
                sec = sec.strip()
                if not sec:
                    continue
                
                # Trích xuất dòng tiêu đề nhỏ để boost
                lines = sec.split("\n")
                heading = lines[0].strip() if lines else ""
                
                chunk_text = f"{main_title}\n## {sec}"
                # Boost tiêu đề nhỏ và tiêu đề chính
                search_text = f"{heading} {heading} {main_title} {chunk_text}"
                
                chunks.append({
                    "source": file_name,
                    "content": chunk_text,
                    "search_content": search_text
                })
        except Exception as e:
            logger.error("Lỗi khi đọc file %s: %s", file_name, e)

    # 2. Parse vat lieu.md
    parse_markdown_file(os.path.join(data_dir, "vat lieu.md"), "vat lieu.md")
    
    # 3. Parse thieu chuan thiet ke.md
    parse_markdown_file(os.path.join(data_dir, "thieu chuan thiet ke.md"), "thieu chuan thiet ke.md")
    
    return chunks


class DocumentSearcher:
    """
    Bộ tìm kiếm thông tin bằng thuật toán TF-IDF và độ tương đồng Cosine.
    """
    def __init__(self, data_dir=None):
        self.chunks = []
        self.vectorizer = TfidfVectorizer(
            lowercase=True,
            # Sử dụng cả từ đơn và từ ghép 2-3 chữ để tăng độ chính xác tìm kiếm tiếng Việt
            ngram_range=(1, 3), 
            token_pattern=r'(?u)\b\w+\b'
        )
        self.tfidf_matrix = None
        
        if data_dir:
            self.load_and_index(data_dir)

    def load_and_index(self, data_dir):
        """
        Nạp dữ liệu từ thư mục và xây dựng bộ chỉ mục vector.
        """
        logger.info("Bắt đầu nạp dữ liệu mẫu từ thư mục: %s", data_dir)
        self.chunks = load_data_chunks(data_dir)
        
        if not self.chunks:
            logger.warning("Không tìm thấy dữ liệu mẫu nào trong thư mục %s!", data_dir)
            return False
        
        # Lấy danh sách nội dung tìm kiếm đã được boost để huấn luyện TF-IDF
        corpus = [chunk["search_content"] for chunk in self.chunks]
        
        try:
            self.tfidf_matrix = self.vectorizer.fit_transform(corpus)
            logger.info("Đã lập chỉ mục thành công %d đoạn dữ liệu.", len(self.chunks))
            return True
        except Exception as e:
            logger.error("Lỗi khi xây dựng ma trận TF-IDF: %s", e)
            return False

    def search(self, query, threshold=0.15):
        """
        Tìm kiếm đoạn thông tin phù hợp nhất với câu hỏi của người dùng.
        Trả về: (chunk_content, similarity_score, source_file) hoặc (None, 0.0, None)
        """
        if not self.chunks or self.tfidf_matrix is None:
            logger.warning("Chưa có dữ liệu chỉ mục để tìm kiếm.")
            return None, 0.0, None
            
        try:
            # Vector hóa câu hỏi của người dùng
            query_vec = self.vectorizer.transform([query])
            
            # Tính toán độ tương đồng Cosine giữa query và toàn bộ các chunks
            similarities = cosine_similarity(query_vec, self.tfidf_matrix).flatten()
            
            # Tìm index có độ tương đồng lớn nhất
            best_idx = similarities.argmax()
            best_score = similarities[best_idx]
            
            logger.info("Kết quả tìm kiếm cho '%s': điểm tương đồng tốt nhất là %.4f", query, best_score)
            
            if best_score >= threshold:
                best_chunk = self.chunks[best_idx]
                return best_chunk["content"], best_score, best_chunk["source"]
                
        except Exception as e:
            logger.error("Lỗi trong quá trình tìm kiếm TF-IDF: %s", e)
            
        return None, 0.0, None
