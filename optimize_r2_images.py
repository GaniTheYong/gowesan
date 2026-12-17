#!/usr/bin/env python3
"""Optimize all images in R2 — resize large images + compress to reduce loading time.

Usage:
  python3 optimize_r2_images.py [--dry-run] [--max-width 1600] [--quality 82] [--min-kb 200]
"""

import sys, os, io, tempfile, shutil
from PIL import Image

def main():
    dry_run = '--dry-run' in sys.argv
    max_width = int(next((a.split('=')[1] for a in sys.argv if a.startswith('--max-width=')), 1600))
    quality = int(next((a.split('=')[1] for a in sys.argv if a.startswith('--quality=')), 82))
    min_kb = int(next((a.split('=')[1] for a in sys.argv if a.startswith('--min-kb=')), 200))

    from app import create_app
    import boto3

    app = create_app()
    with app.app_context():
        r2 = boto3.client('s3',
            endpoint_url=app.config['R2_ENDPOINT'],
            aws_access_key_id=app.config['R2_ACCESS_KEY'],
            aws_secret_access_key=app.config['R2_SECRET_KEY'])
        bucket = app.config['R2_BUCKET']

        # Collect all objects
        objects = []
        for prefix in ['articles/', 'avatars/', 'communities/', 'events/', 'listings/', 'places/']:
            continuation_token = None
            while True:
                kwargs = {'Bucket': bucket, 'Prefix': prefix, 'MaxKeys': 200}
                if continuation_token:
                    kwargs['ContinuationToken'] = continuation_token
                resp = r2.list_objects_v2(**kwargs)
                for obj in resp.get('Contents', []):
                    objects.append(obj)
                if not resp.get('IsTruncated'):
                    break
                continuation_token = resp.get('NextContinuationToken')

        print(f"Found {len(objects)} objects total")

        # Filter to large files
        large = [(o['Size'], o['Key'], o.get('ContentType', '')) for o in objects
                 if o['Size'] > min_kb * 1024
                 and o['Key'].rsplit('.', 1)[-1].lower() in ('jpg', 'jpeg', 'png', 'webp')]
        large.sort(reverse=True)
        print(f"Images > {min_kb}KB: {len(large)}")
        total_before = sum(s for s, _, _ in large) / (1024 * 1024)

        processed = 0
        saved = 0
        errors = 0
        tmpdir = tempfile.mkdtemp(prefix='r2_optimize_')

        for idx, (orig_size, key, content_type) in enumerate(large):
            try:
                suffix = key.rsplit('.', 1)[-1].lower()
                size_mb = orig_size / (1024*1024)
                tmp_path = os.path.join(tmpdir, f"{idx:04d}.{suffix}")

                # Download
                if not dry_run:
                    r2.download_file(bucket, key, tmp_path)

                if dry_run:
                    # Estimate: JPEG recompress ≈ 85% reduction, PNG→JPEG ≈ 90%
                    if suffix in ('jpg', 'jpeg', 'webp'):
                        est = orig_size * 0.15
                    else:
                        est = orig_size * 0.10
                    saved += orig_size - est
                    processed += 1
                    est_mb = est / (1024*1024)
                    print(f"  ~  {size_mb:.1f}MB → ~{est_mb:.2f}MB  (est. {((1-est/orig_size)*100):.0f}%)  {key}")
                    continue

                # Open & process
                img = Image.open(tmp_path)
                w, h = img.size
                is_png = suffix == 'png'
                has_alpha = img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info)

                # Convert RGBA/LA/P with transparency to JPEG on white background
                if has_alpha and not is_png:
                    bg = Image.new('RGB', img.size, (255, 255, 255))
                    if img.mode == 'RGBA':
                        bg.paste(img, mask=img.split()[3])
                    elif img.mode == 'LA':
                        bg.paste(img, mask=img.split()[1])
                    else:
                        bg.paste(img)
                    img = bg
                elif img.mode in ('RGBA', 'LA', 'P'):
                    # PNG with transparency — keep as PNG, just optimize
                    if img.mode == 'P':
                        img = img.convert('RGBA')

                # Resize if too wide
                needs_resize = w > max_width
                if needs_resize:
                    ratio = max_width / w
                    new_h = int(h * ratio)
                    img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)

                # Determine output format
                if is_png and img.mode in ('RGBA', 'LA'):
                    # Keep transparent PNG
                    out_path = os.path.join(tmpdir, f"{idx:04d}_opt.png")
                    img.save(out_path, 'PNG', optimize=True)
                    content_type_out = 'image/png'
                else:
                    # Convert to JPEG
                    if img.mode != 'RGB':
                        img = img.convert('RGB')
                    out_path = os.path.join(tmpdir, f"{idx:04d}_opt.jpg")
                    img.save(out_path, 'JPEG', quality=quality, optimize=True)
                    content_type_out = 'image/jpeg'

                new_size = os.path.getsize(out_path)
                new_size_mb = new_size / (1024*1024)

                # Upload overwriting original
                with open(out_path, 'rb') as f:
                    r2.put_object(
                        Bucket=bucket,
                        Key=key,
                        Body=f.read(),
                        ContentType=content_type_out
                    )

                reduction = (1 - new_size / orig_size) * 100 if orig_size > 0 else 0
                saved += orig_size - new_size
                processed += 1
                print(f"  OK  {size_mb:.1f}MB → {new_size_mb:.2f}MB  ({reduction:.0f}%)  {key}")

            except Exception as e:
                errors += 1
                print(f" ERR  {key}: {e}")

        shutil.rmtree(tmpdir, ignore_errors=True)

        saved_mb = saved / (1024*1024)
        print()
        print(f"{'[DRY RUN] — ' if dry_run else ''}Processed: {processed}/{len(large)} images")
        print(f"Before: {total_before:.1f} MB → Estimated saving: {saved_mb:.1f} MB ({saved_mb/total_before*100:.0f}%)")
        if errors:
            print(f"Errors: {errors}")
        if dry_run:
            print("\nRun without --dry-run to apply optimizations.")


if __name__ == '__main__':
    main()
