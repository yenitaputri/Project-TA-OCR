from flask import Flask, request, jsonify
import tempfile
import os
from ocr import process_pdf

app = Flask(__name__)

@app.route('/ocr', methods=['POST'])
def ocr_api():
    if 'dokumen' not in request.files:
        return jsonify({
            "ok": False,
            "error": "No file uploaded"
        }), 400

    file = request.files['dokumen']

    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    file.save(temp.name)

    try:
        result = process_pdf(temp.name)
        return jsonify(result)

    except Exception as e:
        return jsonify({
            "ok": False,
            "error": str(e)
        }), 500

    finally:
        try:
            os.unlink(temp.name)
        except:
            pass

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)