import os
import tempfile
from typing import List, Dict, Any
import logging
from uuid import UUID

# Для работы с разными типами документов
from PyPDF2 import PdfReader
from docx import Document as DocxDocument
import markdown
from bs4 import BeautifulSoup  # понадобится для очистки HTML

logger = logging.getLogger(__name__)


class DocumentProcessor:
    """
    Класс для обработки документов: парсинг, чанкинг, извлечение текста
    """

    def __init__(self, chunk_size: int = 512, chunk_overlap: int = 50):
        """
        Args:
            chunk_size: Размер чанка в токенах (приблизительно)
            chunk_overlap: Перекрытие между чанками
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    async def process_document(self, file_content: bytes, filename: str) -> List[Dict[str, Any]]:
        """
        Основной метод обработки документа

        Args:
            file_content: Содержимое файла в байтах
            filename: Имя файла для определения типа

        Returns:
            List[Dict]: Список чанков с текстом и метаданными
        """
        # Определяем тип файла по расширению
        file_extension = filename.split('.')[-1].lower()

        # Извлекаем текст в зависимости от типа
        if file_extension == 'pdf':
            text = await self._extract_pdf(file_content)
        elif file_extension == 'docx':
            text = await self._extract_docx(file_content)
        elif file_extension == 'txt':
            text = await self._extract_txt(file_content)
        elif file_extension == 'md':
            text = await self._extract_md(file_content)
        else:
            raise ValueError(f"Unsupported file type: {file_extension}")

        # Разбиваем на чанки
        chunks = self._split_into_chunks(text)

        # Создаем структуру для каждого чанка
        result = []
        for i, chunk_text in enumerate(chunks):
            result.append({
                "text": chunk_text,
                "metadata": {
                    "source": filename,
                    "chunk_index": i,
                    "total_chunks": len(chunks),
                    "file_type": file_extension
                }
            })

        logger.info(f"Processed {filename}: {len(chunks)} chunks created")
        return result

    async def _extract_pdf(self, content: bytes) -> str:
        """Извлечение текста из PDF"""
        try:
            # Сохраняем во временный файл
            with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp_file:
                tmp_file.write(content)
                tmp_path = tmp_file.name

            # Читаем PDF
            text = ""
            with open(tmp_path, 'rb') as file:
                pdf_reader = PdfReader(file)
                for page in pdf_reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"

            # Удаляем временный файл
            os.unlink(tmp_path)

            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting PDF: {e}")
            raise

    async def _extract_docx(self, content: bytes) -> str:
        """Извлечение текста из DOCX"""
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix='.docx') as tmp_file:
                tmp_file.write(content)
                tmp_path = tmp_file.name

            # Читаем DOCX
            doc = DocxDocument(tmp_path)
            text = "\n".join([paragraph.text for paragraph in doc.paragraphs])

            os.unlink(tmp_path)
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting DOCX: {e}")
            raise

    async def _extract_txt(self, content: bytes) -> str:
        """Извлечение текста из TXT"""
        try:
            text = content.decode('utf-8')
            return text.strip()
        except UnicodeDecodeError:
            # Пробуем другие кодировки
            try:
                text = content.decode('cp1251')
                return text.strip()
            except:
                raise ValueError("Cannot decode text file")

    async def _extract_md(self, content: bytes) -> str:
        """Извлечение текста из Markdown"""
        try:
            md_text = content.decode('utf-8')
            # Конвертируем Markdown в HTML, затем извлекаем текст
            html = markdown.markdown(md_text)
            soup = BeautifulSoup(html, 'html.parser')
            text = soup.get_text()
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting Markdown: {e}")
            raise

    def _split_into_chunks(self, text: str) -> List[str]:
        """
        Разбивает текст на чанки с перекрытием

        Принцип работы:
        1. Разбиваем текст на предложения
        2. Группируем предложения в чанки
        3. Добавляем перекрытие для сохранения контекста
        """
        # Разбиваем на предложения (по точкам, вопросительным и восклицательным знакам)
        sentences = self._split_into_sentences(text)

        chunks = []
        current_chunk = []
        current_length = 0

        for sentence in sentences:
            sentence_length = len(sentence.split())

            # Если текущий чанк + новое предложение не превышают лимит
            if current_length + sentence_length <= self.chunk_size:
                current_chunk.append(sentence)
                current_length += sentence_length
            else:
                # Сохраняем текущий чанк
                if current_chunk:
                    chunks.append(' '.join(current_chunk))

                # Начинаем новый чанк с перекрытием
                # Берем последние предложения для перекрытия
                overlap_sentences = []
                overlap_length = 0

                # Берем предложения из конца предыдущего чанка для создания перекрытия
                for prev_sentence in reversed(current_chunk):
                    sent_len = len(prev_sentence.split())
                    if overlap_length + sent_len <= self.chunk_overlap:
                        overlap_sentences.insert(0, prev_sentence)
                        overlap_length += sent_len
                    else:
                        break

                # Начинаем новый чанк с перекрывающимися предложениями
                current_chunk = overlap_sentences + [sentence]
                current_length = overlap_length + sentence_length

        # Добавляем последний чанк
        if current_chunk:
            chunks.append(' '.join(current_chunk))

        # Если нет ни одного чанка (текст пустой), возвращаем пустой список
        if not chunks and text.strip():
            chunks = [text.strip()]

        return chunks

    def _split_into_sentences(self, text: str) -> List[str]:
        """Простое разбиение на предложения"""
        # Заменяем переносы строк на пробелы
        text = text.replace('\n', ' ')

        # Разбиваем по знакам препинания
        import re
        sentences = re.split(r'[.!?]+', text)

        # Удаляем пустые предложения и обрезаем пробелы
        sentences = [s.strip() for s in sentences if s.strip()]

        return sentences