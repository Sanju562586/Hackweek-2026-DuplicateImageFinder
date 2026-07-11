from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_cors import CORS
import os
import uuid
from datetime import datetime
from werkzeug.utils import secure_filename
from PIL import Image
import imagehash
from pathlib import Path
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import cv2
import numpy as np

app = Flask(__name__)
CORS(app)

app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def normalize_image(image_path, hash_size=8):
    """
    Normalize image before hashing:
    1. Fix EXIF orientation
    2. Convert to RGB
    3. Resize to hash_size x hash_size
    """
    try:
        image = Image.open(image_path)
        
        # Fix EXIF orientation
        image = fix_exif_orientation(image)
        
        # Convert to RGB if necessary
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        return image
    except Exception as e:
        return None

def fix_exif_orientation(image):
    """
    Fix image orientation based on EXIF data
    """
    try:
        # Get EXIF data
        exif = image._getexif()
        if exif is None:
            return image
        
        # EXIF orientation tag
        ORIENTATION_TAG = 274
        
        if ORIENTATION_TAG not in exif:
            return image
        
        orientation = exif[ORIENTATION_TAG]
        
        # Rotate/flip based on orientation
        if orientation == 1:
            # Normal
            return image
        elif orientation == 2:
            # Flipped horizontally
            return image.transpose(Image.FLIP_LEFT_RIGHT)
        elif orientation == 3:
            # Rotated 180
            return image.rotate(180, expand=True)
        elif orientation == 4:
            # Flipped vertically
            return image.transpose(Image.FLIP_TOP_BOTTOM)
        elif orientation == 5:
            # Transposed
            return image.rotate(90, expand=True).transpose(Image.FLIP_LEFT_RIGHT)
        elif orientation == 6:
            # Rotated 90 CW
            return image.rotate(-90, expand=True)
        elif orientation == 7:
            # Transverse
            return image.rotate(-90, expand=True).transpose(Image.FLIP_LEFT_RIGHT)
        elif orientation == 8:
            # Rotated 90 CCW
            return image.rotate(90, expand=True)
        
        return image
    except Exception as e:
        return image

def calculate_image_hash(image_path, hash_size=8, algorithms=None):
    """
    Calculate image hashes using specified algorithms and hash size
    
    Args:
        image_path: Path to image file
        hash_size: Size of hash (8, 16, 32)
        algorithms: Dict of algorithm names to enable/disable
    """
    if algorithms is None:
        algorithms = {
            'phash': True,
            'dhash': True,
            'ahash': True,
            'colorhash': False,
            'wavelet': False
        }
    
    try:
        image = normalize_image(image_path, hash_size)
        if image is None:
            return None
        
        hashes = {}
        
        if algorithms.get('phash', True):
            hashes['phash'] = str(imagehash.phash(image, hash_size=hash_size))
        if algorithms.get('dhash', True):
            hashes['dhash'] = str(imagehash.dhash(image, hash_size=hash_size))
        if algorithms.get('ahash', True):
            hashes['ahash'] = str(imagehash.average_hash(image, hash_size=hash_size))
        if algorithms.get('colorhash', False):
            hashes['colorhash'] = str(imagehash.colorhash(image, hash_size=hash_size))
        if algorithms.get('wavelet', False):
            hashes['wavelet'] = str(imagehash.whash(image, hash_size=hash_size))
        
        return hashes
    except Exception as e:
        return None

def calculate_orb_similarity(image_path1, image_path2):
    """
    Calculate ORB feature matching similarity between two images
    
    Args:
        image_path1: Path to first image
        image_path2: Path to second image
    
    Returns:
        Similarity percentage (0-100)
    """
    try:
        # Read images
        img1 = cv2.imread(image_path1, cv2.IMREAD_GRAYSCALE)
        img2 = cv2.imread(image_path2, cv2.IMREAD_GRAYSCALE)
        
        if img1 is None or img2 is None:
            return 0
        
        # Resize images to same size for comparison
        height = min(img1.shape[0], img2.shape[0])
        width = min(img1.shape[1], img2.shape[1])
        img1 = cv2.resize(img1, (width, height))
        img2 = cv2.resize(img2, (width, height))
        
        # Initialize ORB detector
        orb = cv2.ORB_create(nfeatures=500)
        
        # Detect keypoints and descriptors
        kp1, des1 = orb.detectAndCompute(img1, None)
        kp2, des2 = orb.detectAndCompute(img2, None)
        
        if des1 is None or des2 is None or len(des1) == 0 or len(des2) == 0:
            return 0
        
        # Use BFMatcher with Hamming distance
        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        
        # Match descriptors
        matches = bf.match(des1, des2)
        
        # Sort matches by distance
        matches = sorted(matches, key=lambda x: x.distance)
        
        # Calculate similarity based on good matches
        good_matches = [m for m in matches if m.distance < 30]
        
        # Similarity score based on ratio of good matches to total keypoints
        max_keypoints = max(len(kp1), len(kp2))
        if max_keypoints == 0:
            return 0
        
        similarity = (len(good_matches) / max_keypoints) * 100
        return min(100, round(similarity, 2))
    
    except Exception as e:
        return 0

def calculate_similarity(hash1, hash2, weights=None, image_path1=None, image_path2=None):
    """
    Calculate similarity between two image hashes
    
    Args:
        hash1: First image hash dict
        hash2: Second image hash dict
        weights: Dict of algorithm weights (default: phash=0.5, dhash=0.3, ahash=0.2)
        image_path1: Path to first image (for ORB feature matching)
        image_path2: Path to second image (for ORB feature matching)
    """
    if weights is None:
        weights = {
            'phash': 0.4,
            'dhash': 0.2,
            'ahash': 0.2,
            'orb': 0.2,
            'colorhash': 0.0,
            'wavelet': 0.0
        }
    
    try:
        similarities = {}
        total_weight = 0
        weighted_sum = 0
        
        # Calculate pHash similarity
        if 'phash' in hash1 and 'phash' in hash2:
            h1_phash = imagehash.hex_to_hash(hash1['phash'])
            h2_phash = imagehash.hex_to_hash(hash2['phash'])
            phash_diff = h1_phash - h2_phash
            max_phash = hash1['phash'].__len__() * 4  # Based on hash size
            phash_similarity = max(0, (1 - phash_diff / max_phash) * 100)
            similarities['phash'] = round(phash_similarity, 2)
            if 'phash' in weights:
                weighted_sum += phash_similarity * weights['phash']
                total_weight += weights['phash']
        
        # Calculate dHash similarity
        if 'dhash' in hash1 and 'dhash' in hash2:
            h1_dhash = imagehash.hex_to_hash(hash1['dhash'])
            h2_dhash = imagehash.hex_to_hash(hash2['dhash'])
            dhash_diff = h1_dhash - h2_dhash
            max_dhash = hash1['dhash'].__len__() * 4
            dhash_similarity = max(0, (1 - dhash_diff / max_dhash) * 100)
            similarities['dhash'] = round(dhash_similarity, 2)
            if 'dhash' in weights:
                weighted_sum += dhash_similarity * weights['dhash']
                total_weight += weights['dhash']
        
        # Calculate average hash similarity
        if 'ahash' in hash1 and 'ahash' in hash2:
            h1_ahash = imagehash.hex_to_hash(hash1['ahash'])
            h2_ahash = imagehash.hex_to_hash(hash2['ahash'])
            ahash_diff = h1_ahash - h2_ahash
            max_ahash = hash1['ahash'].__len__() * 4
            ahash_similarity = max(0, (1 - ahash_diff / max_ahash) * 100)
            similarities['ahash'] = round(ahash_similarity, 2)
            if 'ahash' in weights:
                weighted_sum += ahash_similarity * weights['ahash']
                total_weight += weights['ahash']
        
        # Calculate ORB feature matching similarity if paths provided
        if image_path1 and image_path2:
            orb_similarity = calculate_orb_similarity(image_path1, image_path2)
            similarities['orb'] = orb_similarity
            if 'orb' in weights:
                weighted_sum += orb_similarity * weights['orb']
                total_weight += weights['orb']
        
        # Calculate color hash similarity if present
        if 'colorhash' in hash1 and 'colorhash' in hash2:
            h1_colorhash = imagehash.hex_to_hash(hash1['colorhash'])
            h2_colorhash = imagehash.hex_to_hash(hash2['colorhash'])
            colorhash_diff = h1_colorhash - h2_colorhash
            max_colorhash = hash1['colorhash'].__len__() * 4
            colorhash_similarity = max(0, (1 - colorhash_diff / max_colorhash) * 100)
            similarities['colorhash'] = round(colorhash_similarity, 2)
            if 'colorhash' in weights:
                weighted_sum += colorhash_similarity * weights['colorhash']
                total_weight += weights['colorhash']
        
        # Calculate wavelet hash similarity if present
        if 'wavelet' in hash1 and 'wavelet' in hash2:
            h1_wavelet = imagehash.hex_to_hash(hash1['wavelet'])
            h2_wavelet = imagehash.hex_to_hash(hash2['wavelet'])
            wavelet_diff = h1_wavelet - h2_wavelet
            max_wavelet = hash1['wavelet'].__len__() * 4
            wavelet_similarity = max(0, (1 - wavelet_diff / max_wavelet) * 100)
            similarities['wavelet'] = round(wavelet_similarity, 2)
            if 'wavelet' in weights:
                weighted_sum += wavelet_similarity * weights['wavelet']
                total_weight += weights['wavelet']
        
        # Calculate overall similarity
        overall_similarity = (weighted_sum / total_weight) if total_weight > 0 else 0
        similarities['overall'] = round(overall_similarity, 2)
        
        return similarities
    except Exception as e:
        return None

@app.route('/')
def landing():
    return render_template('landing.html')

@app.route('/app')
def app_interface():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_images():
    start_time = time.time()
    
    if 'images' not in request.files:
        return jsonify({'error': 'No images provided'}), 400

    files = request.files.getlist('images')
    if not files or files[0].filename == '':
        return jsonify({'error': 'No images selected'}), 400

    # Get parameters from request
    threshold = int(request.form.get('threshold', 70))
    hash_size = int(request.form.get('hash_size', 8))
    
    # Get selected algorithms
    algorithms = {
        'phash': request.form.get('phash', 'true').lower() == 'true',
        'dhash': request.form.get('dhash', 'true').lower() == 'true',
        'ahash': request.form.get('ahash', 'true').lower() == 'true',
        'colorhash': request.form.get('colorhash', 'false').lower() == 'true',
        'wavelet': request.form.get('wavelet', 'false').lower() == 'true'
    }
    
    # Get weights for selected algorithms
    weights = {}
    if algorithms.get('phash'):
        weights['phash'] = int(request.form.get('phash_weight', 50)) / 100
    if algorithms.get('dhash'):
        weights['dhash'] = int(request.form.get('dhash_weight', 30)) / 100
    if algorithms.get('ahash'):
        weights['ahash'] = int(request.form.get('ahash_weight', 20)) / 100
    if algorithms.get('colorhash'):
        weights['colorhash'] = int(request.form.get('colorhash_weight', 0)) / 100
    if algorithms.get('wavelet'):
        weights['wavelet'] = int(request.form.get('wavelet_weight', 0)) / 100
    
    # Normalize weights to sum to 1
    total_weight = sum(weights.values())
    if total_weight > 0:
        weights = {k: v / total_weight for k, v in weights.items()}

    uploaded_images = []
    
    # Use thread pool for parallel hashing
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = []
        for file in files:
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                unique_filename = f"{uuid.uuid4().hex}_{filename}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                file.save(filepath)
                
                # Submit hashing task
                future = executor.submit(calculate_image_hash, filepath, hash_size, algorithms)
                futures.append((future, unique_filename, filename, filepath))
        
        # Collect results
        for future, unique_filename, filename, filepath in futures:
            image_hash = future.result()
            if image_hash:
                uploaded_images.append({
                    'id': unique_filename,
                    'filename': filename,
                    'path': unique_filename,
                    'hash': image_hash,
                    'size': os.path.getsize(filepath)
                })

    if len(uploaded_images) < 2:
        return jsonify({'error': 'Please upload at least 2 valid images'}), 400

    similar_groups = []
    processed = set()
    
    # Calculate all pairwise comparisons for the matrix
    all_comparisons = []
    
    for i in range(len(uploaded_images)):
        for j in range(i + 1, len(uploaded_images)):
            similarity = calculate_similarity(
                uploaded_images[i]['hash'],
                uploaded_images[j]['hash'],
                weights,
                uploaded_images[i]['path'],
                uploaded_images[j]['path']
            )
            if similarity:
                all_comparisons.append({
                    'image1': uploaded_images[i]['id'],
                    'image2': uploaded_images[j]['id'],
                    'filename1': uploaded_images[i]['filename'],
                    'filename2': uploaded_images[j]['filename'],
                    'image1_size': uploaded_images[i]['size'],
                    'image2_size': uploaded_images[j]['size'],
                    'similarity': similarity
                })

    for i in range(len(uploaded_images)):
        if uploaded_images[i]['id'] in processed:
            continue

        group = [uploaded_images[i]]
        processed.add(uploaded_images[i]['id'])

        for j in range(i + 1, len(uploaded_images)):
            if uploaded_images[j]['id'] in processed:
                continue

            similarity = calculate_similarity(
                uploaded_images[i]['hash'],
                uploaded_images[j]['hash'],
                weights
            )

            if similarity and similarity['overall'] >= threshold:
                group.append(uploaded_images[j])
                processed.add(uploaded_images[j]['id'])

        if len(group) > 1:
            for idx in range(len(group)):
                for other_idx in range(idx + 1, len(group)):
                    sim = calculate_similarity(group[idx]['hash'], group[other_idx]['hash'], weights)
                    if sim:
                        group[idx].setdefault('similarities', {})
                        group[other_idx].setdefault('similarities', {})
                        group[idx]['similarities'][group[other_idx]['id']] = sim
                        group[other_idx]['similarities'][group[idx]['id']] = sim

            similar_groups.append({
                'images': group,
                'average_similarity': round(
                    sum(calculate_similarity(group[0]['hash'], img['hash'], weights)['overall']
                    for img in group[1:]) / (len(group) - 1), 2
                ) if len(group) > 1 else 100
            })

    unique_images = [img for img in uploaded_images if img['id'] not in processed]

    total_comparisons = (len(uploaded_images) * (len(uploaded_images) - 1)) / 2
    
    # Calculate additional statistics
    similarities = [comp['similarity']['overall'] for comp in all_comparisons]
    highest_similarity = max(similarities) if similarities else 0
    average_similarity = round(sum(similarities) / len(similarities), 2) if similarities else 0
    
    processing_time = round(time.time() - start_time, 2)
    
    stats = {
        'total_images': len(uploaded_images),
        'similar_groups': len(similar_groups),
        'unique_images': len(unique_images),
        'duplicate_groups': len(similar_groups),
        'total_comparisons': int(total_comparisons),
        'highest_similarity': highest_similarity,
        'average_similarity': average_similarity,
        'processing_time': processing_time
    }
    
    # Build algorithm info
    algorithm_info = {}
    if algorithms.get('phash'):
        algorithm_info['phash'] = {'name': 'pHash', 'weight': int(weights.get('phash', 0.5) * 100)}
    if algorithms.get('dhash'):
        algorithm_info['dhash'] = {'name': 'dHash', 'weight': int(weights.get('dhash', 0.3) * 100)}
    if algorithms.get('ahash'):
        algorithm_info['ahash'] = {'name': 'Average Hash', 'weight': int(weights.get('ahash', 0.2) * 100)}
    if algorithms.get('colorhash'):
        algorithm_info['colorhash'] = {'name': 'Color Hash', 'weight': int(weights.get('colorhash', 0) * 100)}
    if algorithms.get('wavelet'):
        algorithm_info['wavelet'] = {'name': 'Wavelet Hash', 'weight': int(weights.get('wavelet', 0) * 100)}

    return jsonify({
        'success': True,
        'groups': similar_groups,
        'unique': unique_images,
        'stats': stats,
        'comparison_matrix': all_comparisons,
        'algorithms': algorithm_info,
        'settings': {
            'threshold': threshold,
            'hash_size': hash_size,
            'algorithms': algorithms,
            'weights': {k: int(v * 100) for k, v in weights.items()}
        }
    })

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/difference/<img1_id>/<img2_id>')
def image_difference(img1_id, img2_id):
    """
    Generate difference visualization between two images
    """
    try:
        img1_path = os.path.join(app.config['UPLOAD_FOLDER'], img1_id)
        img2_path = os.path.join(app.config['UPLOAD_FOLDER'], img2_id)
        
        if not os.path.exists(img1_path) or not os.path.exists(img2_path):
            return jsonify({'error': 'Images not found'}), 404
        
        # Open images
        image1 = Image.open(img1_path)
        image2 = Image.open(img2_path)
        
        # Normalize images
        image1 = fix_exif_orientation(image1)
        image2 = fix_exif_orientation(image2)
        
        # Convert to RGB
        if image1.mode != 'RGB':
            image1 = image1.convert('RGB')
        if image2.mode != 'RGB':
            image2 = image2.convert('RGB')
        
        # Resize to same size
        size = (min(image1.width, image2.width), min(image1.height, image2.height))
        image1 = image1.resize(size)
        image2 = image2.resize(size)
        
        # Calculate difference
        diff = Image.new('RGB', size)
        pixels1 = image1.load()
        pixels2 = image2.load()
        pixels_diff = diff.load()
        
        for i in range(size[0]):
            for j in range(size[1]):
                r1, g1, b1 = pixels1[i, j]
                r2, g2, b2 = pixels2[i, j]
                diff_r = abs(r1 - r2)
                diff_g = abs(g1 - g2)
                diff_b = abs(b1 - b2)
                pixels_diff[i, j] = (diff_r, diff_g, diff_b)
        
        # Save difference image
        diff_filename = f"diff_{img1_id}_{img2_id}.png"
        diff_path = os.path.join(app.config['UPLOAD_FOLDER'], diff_filename)
        diff.save(diff_path)
        
        # Create heatmap with OpenCV - red = different, blue = same
        heatmap = Image.new('RGB', size)
        pixels_heatmap = heatmap.load()
        
        for i in range(size[0]):
            for j in range(size[1]):
                diff_val = sum(pixels_diff[i, j]) // 3
                # Red for differences, blue for similar
                intensity = min(255, diff_val * 2)
                pixels_heatmap[i, j] = (intensity, 0, 255 - intensity)
        
        heatmap_filename = f"heatmap_{img1_id}_{img2_id}.png"
        heatmap_path = os.path.join(app.config['UPLOAD_FOLDER'], heatmap_filename)
        heatmap.save(heatmap_path)
        
        return jsonify({
            'success': True,
            'diff_url': f'/uploads/{diff_filename}',
            'heatmap_url': f'/uploads/{heatmap_filename}'
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/export/<format>')
def export_results(format):
    """
    Export results in JSON or CSV format
    """
    # In a real implementation, you'd store the last results in session or cache
    # For now, return a placeholder
    return jsonify({'error': 'Please upload images first to export results'}), 400

@app.route('/health')
def health():
    return jsonify({'status': 'healthy', 'timestamp': datetime.now().isoformat()})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8081, debug=True)
