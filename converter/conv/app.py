from flask import Flask, render_template, request, send_file, jsonify
from PIL import Image
import os
import uuid
import io
import base64
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader

app = Flask(__name__)
conversion_sessions = {}

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/convert', methods=['POST'])
def convert_files():
    try:
        files = request.files.getlist('files')
        target_format = request.form.get('format', 'PNG').upper()
        supported = {'JPEG', 'PNG', 'BMP', 'GIF', 'WEBP', 'ICO', 'PDF'}
        if not files or target_format not in supported:
            return jsonify({'error': 'Неверный формат или файлы не выбраны'}), 400

        converted_files = []
        for file in files:
            if not file.filename:
                continue
            name_without_ext = os.path.splitext(file.filename)[0]
            output_filename = f"{name_without_ext}.{target_format.lower()}"

            # Превью (оригинальное)
            original_img = Image.open(file.stream)
            preview_buffer = io.BytesIO()
            original_img.thumbnail((100, 100), Image.LANCZOS)
            original_img.save(preview_buffer, format='PNG')
            preview_buffer.seek(0)
            preview_b64 = base64.b64encode(preview_buffer.getvalue()).decode('utf-8')

            # Конвертация
            img = original_img.copy()
            if target_format == 'JPEG' and img.mode in ('RGBA', 'P'):
                img = img.convert('RGB')
            elif target_format == 'ICO':
                sizes = [(16,16), (32,32), (48,48)]
                buffer = io.BytesIO()
                img.save(buffer, format='ICO', sizes=sizes)
                buffer.seek(0)
                data = buffer.getvalue()
            else:
                buffer = io.BytesIO()
                img.save(buffer, format=target_format)
                buffer.seek(0)
                data = buffer.getvalue()

            # Сохраняем в сессии
            file_id = str(uuid.uuid4())
            conversion_sessions[file_id] = {
                'filename': output_filename,
                'data': data,
                'format': target_format
            }
            converted_files.append({
                'id': file_id,
                'original_name': file.filename,
                'converted_name': output_filename,
                'preview': f"image/png;base64,{preview_b64}",
                'format': target_format,
                'is_pdf': False
            })

        # PDF отдельно
        if target_format == 'PDF':
            pdf_buffer = io.BytesIO()
            c = canvas.Canvas(pdf_buffer, pagesize=A4)
            width, height = A4
            for file in files:
                if not file.filename or not file.content_type.startswith('image/'):
                    continue
                try:
                    img = Image.open(file.stream)
                    if img.mode in ('RGBA', 'P'):
                        img = img.convert('RGB')
                    img_w, img_h = img.size
                    scale = min(width / img_w, height / img_h, 1.0)
                    new_w = img_w * scale
                    new_h = img_h * scale
                    x = (width - new_w) / 2
                    y = (height - new_h) / 2
                    img_reader = ImageReader(img)
                    c.drawImage(img_reader, x, y, new_w, new_h)
                    c.showPage()
                except:
                    continue
            c.save()
            pdf_buffer.seek(0)
            file_id = str(uuid.uuid4())
            pdf_data = pdf_buffer.getvalue()
            conversion_sessions[file_id] = {
                'filename': 'converted.pdf',
                'data': pdf_data,
                'format': 'PDF'
            }
            # Превью — первое изображение
            preview_b64 = ''
            for file in files:
                try:
                    img = Image.open(file.stream)
                    preview_img = img.copy()
                    preview_img.thumbnail((100, 100), Image.LANCZOS)
                    buf = io.BytesIO()
                    preview_img.save(buf, format='PNG')
                    buf.seek(0)
                    preview_b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
                    break
                except:
                    continue
            converted_files.append({
                'id': file_id,
                'original_name': ', '.join(f.filename for f in files)[:30] + ('...' if len(files) > 2 else ''),
                'converted_name': 'converted.pdf',
                'preview': f"image/png;base64,{preview_b64}",
                'format': 'PDF',
                'is_pdf': True,
                'page_count': len([f for f in files if f.filename])
            })

        return jsonify({'success': True, 'files': converted_files})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/download/<file_id>')
def download_file(file_id):
    if file_id not in conversion_sessions:
        return "Файл не найден", 404
    file_data = conversion_sessions[file_id]
    mime = {
        'PDF': 'application/pdf',
        'JPEG': 'image/jpeg',
        'PNG': 'image/png',
        'GIF': 'image/gif',
        'BMP': 'image/bmp',
        'WEBP': 'image/webp',
        'ICO': 'image/vnd.microsoft.icon'
    }.get(file_data['format'], 'application/octet-stream')
    return send_file(
        io.BytesIO(file_data['data']),
        as_attachment=True,
        download_name=file_data['filename'],
        mimetype=mime
    )

if __name__ == '__main__':
    app.run(debug=True)