/* ============================================
   Gowesan v2 — App JavaScript Helpers
   ============================================ */

// Wait for DOM
document.addEventListener('DOMContentLoaded', function() {

    // ========== Like / Dislike Toggle ==========
    document.querySelectorAll('.like-toggle').forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            e.preventDefault();
            const type = this.dataset.entityType;   // 'listing', 'article', 'place', 'event'
            const id = this.dataset.entityId;
            const vote = this.dataset.vote;          // 'like' or 'dislike'
            const url = '/' + type + 's/api/' + type + 's/' + id + '/like';

            fetch(url, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ type: vote })
            })
            .then(r => r.json())
            .then(data => {
                if (data.status === 'ok') {
                    // Update counts
                    const likeCountEl = document.getElementById('like-count-' + type + '-' + id);
                    const dislikeCountEl = document.getElementById('dislike-count-' + type + '-' + id);
                    if (likeCountEl && data.likes !== undefined) likeCountEl.textContent = data.likes;
                    if (dislikeCountEl && data.dislikes !== undefined) dislikeCountEl.textContent = data.dislikes;
                    // Toggle active state
                    const likeBtn = document.querySelector('.like-toggle[data-entity-type="' + type + '"][data-entity-id="' + id + '"][data-vote="like"]');
                    const dislikeBtn = document.querySelector('.like-toggle[data-entity-type="' + type + '"][data-entity-id="' + id + '"][data-vote="dislike"]');
                    if (likeBtn) likeBtn.classList.toggle('liked', data.user_vote === 'like');
                    if (dislikeBtn) dislikeBtn.classList.toggle('disliked', data.user_vote === 'dislike');
                }
            })
            .catch(err => console.error('Like toggle error:', err));
        });
    });

    // ========== Photo Gallery Thumbnail Switch ==========
    document.querySelectorAll('.gallery-thumb').forEach(function(thumb) {
        thumb.addEventListener('click', function() {
            const primary = document.getElementById('gallery-primary');
            if (primary) {
                primary.src = this.dataset.full;
                primary.alt = this.alt;
            }
            // Update active thumbnail
            document.querySelectorAll('.gallery-thumb').forEach(t => t.classList.remove('active'));
            this.classList.add('active');
        });
    });

    // ========== SOS Button - GPS capture and POST ==========
    const sosBtn = document.getElementById('btn-sos');
    if (sosBtn) {
        sosBtn.addEventListener('click', function() {
            if (!confirm('⚠️ Kirim sinyal darurat? Posisi Anda akan dikirim ke penyelenggara event.')) return;

            sosBtn.disabled = true;
            sosBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Mengirim...';

            if ('geolocation' in navigator) {
                navigator.geolocation.getCurrentPosition(
                    function(pos) {
                        const eventId = sosBtn.dataset.eventId;
                        fetch('/api/event/' + eventId + '/sos', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({
                                lat: pos.coords.latitude,
                                lng: pos.coords.longitude,
                                accuracy: pos.coords.accuracy
                            })
                        })
                        .then(r => r.json())
                        .then(data => {
                            sosBtn.disabled = false;
                            sosBtn.innerHTML = '<i class="bi bi-exclamation-triangle-fill me-1"></i> SOS';
                            alert(data.message || 'Sinyal SOS terkirim! Tim akan segera menuju lokasi Anda.');
                        })
                        .catch(err => {
                            sosBtn.disabled = false;
                            sosBtn.innerHTML = '<i class="bi bi-exclamation-triangle-fill me-1"></i> SOS';
                            alert('Gagal mengirim SOS. Coba lagi atau hubungi panitia langsung.');
                            console.error('SOS error:', err);
                        });
                    },
                    function(err) {
                        sosBtn.disabled = false;
                        sosBtn.innerHTML = '<i class="bi bi-exclamation-triangle-fill me-1"></i> SOS';
                        alert('Tidak dapat mengambil lokasi. Pastikan GPS aktif dan izin lokasi diberikan.');
                        console.error('Geolocation error:', err);
                    },
                    { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
                );
            } else {
                sosBtn.disabled = false;
                sosBtn.innerHTML = '<i class="bi bi-exclamation-triangle-fill me-1"></i> SOS';
                alert('Browser Anda tidak mendukung geolokasi.');
            }
        });
    }

    // ========== Report Modal ==========
    const reportModal = document.getElementById('reportModal');
    if (reportModal) {
        reportModal.addEventListener('show.bs.modal', function(event) {
            const button = event.relatedTarget;
            const type = button.dataset.reportType;
            const id = button.dataset.reportId;
            document.getElementById('report-type').value = type;
            document.getElementById('report-target-id').value = id;
        });
    }

    // ========== Share Buttons ==========
    document.querySelectorAll('.share-copy').forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            e.preventDefault();
            const url = this.dataset.url || window.location.href;
            navigator.clipboard.writeText(url).then(function() {
                const original = btn.innerHTML;
                btn.innerHTML = '<i class="bi bi-check-lg"></i>';
                setTimeout(function() { btn.innerHTML = original; }, 1500);
            }).catch(function() {
                alert('Gagal menyalin link. Silakan salin manual.');
            });
        });
    });

    // ========== Autocomplete Kota (Indonesian cities) ==========
    const kotaList = [
        'Jakarta', 'Bandung', 'Surabaya', 'Yogyakarta', 'Semarang', 'Malang',
        'Bogor', 'Depok', 'Tangerang', 'Bekasi', 'Medan', 'Palembang',
        'Makassar', 'Denpasar', 'Balikpapan', 'Banjarmasin', 'Manado',
        'Solo', 'Magelang', 'Batu', 'Cimahi', 'Cirebon', 'Tasikmalaya',
        'Purwokerto', 'Pekalongan', 'Tegal', 'Salatiga', 'Kediri',
        'Madiun', 'Mojokerto', 'Probolinggo', 'Pasuruan', 'Blitar',
        'Jember', 'Banyuwangi', 'Pontianak', 'Samarinda', 'Palu',
        'Kendari', 'Ambon', 'Jayapura', 'Mataram', 'Kupang',
        'Padang', 'Pekanbaru', 'Jambi', 'Bengkulu', 'Bandar Lampung',
        'Pangkal Pinang', 'Tanjung Pinang', 'Serang'
    ];

    const kotaInputs = document.querySelectorAll('.autocomplete-kota');
    kotaInputs.forEach(function(input) {
        const datalistId = input.id + '-list';
        let datalist = document.getElementById(datalistId);
        if (!datalist) {
            datalist = document.createElement('datalist');
            datalist.id = datalistId;
            input.parentNode.appendChild(datalist);
            kotaList.forEach(function(kota) {
                const opt = document.createElement('option');
                opt.value = kota;
                datalist.appendChild(opt);
            });
        }
        input.setAttribute('list', datalistId);
        input.setAttribute('autocomplete', 'off');
    });

    // ========== Leaflet Map Init Helper ==========
    // Usage: <div id="map" data-lat="-6.2" data-lng="106.8" data-zoom="13"></div>
    const mapEl = document.getElementById('map');
    if (mapEl) {
        const lat = parseFloat(mapEl.dataset.lat) || -6.2;
        const lng = parseFloat(mapEl.dataset.lng) || 106.8;
        const zoom = parseInt(mapEl.dataset.zoom) || 13;

        const map = L.map('map').setView([lat, lng], zoom);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; OpenStreetMap contributors',
            maxZoom: 19
        }).addTo(map);

        // Add single marker if lat/lng provided
        if (mapEl.dataset.lat && mapEl.dataset.lng) {
            const markerLabel = mapEl.dataset.label || '';
            L.marker([lat, lng])
                .addTo(map)
                .bindPopup(markerLabel)
                .openPopup();
        }

        // Add multiple markers from data-markers JSON
        if (mapEl.dataset.markers) {
            try {
                const markers = JSON.parse(mapEl.dataset.markers);
                markers.forEach(function(m) {
                    L.marker([m.lat, m.lng])
                        .addTo(map)
                        .bindPopup(m.name || '');
                });
                // Fit bounds if multiple markers
                if (markers.length > 1) {
                    const bounds = markers.map(m => [m.lat, m.lng]);
                    map.fitBounds(bounds, { padding: [30, 30] });
                }
            } catch(e) {
                console.error('Invalid markers JSON:', e);
            }
        }

        // Expose map globally
        window.gowesanMap = map;
    }

    // ========== Checkbox Bulk Select ==========
    document.querySelectorAll('.bulk-check-all').forEach(function(master) {
        master.addEventListener('change', function() {
            const checkboxes = document.querySelectorAll('.bulk-check-item');
            checkboxes.forEach(function(cb) { cb.checked = master.checked; });
        });
    });

    // ========== Check-in: Get current GPS for form ==========
    document.querySelectorAll('.get-location-btn').forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            e.preventDefault();
            const latInput = document.getElementById(btn.dataset.latTarget || 'checkin-lat');
            const lngInput = document.getElementById(btn.dataset.lngTarget || 'checkin-lng');

            btn.disabled = true;
            btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Mendeteksi...';

            if ('geolocation' in navigator) {
                navigator.geolocation.getCurrentPosition(
                    function(pos) {
                        if (latInput) latInput.value = pos.coords.latitude.toFixed(6);
                        if (lngInput) lngInput.value = pos.coords.longitude.toFixed(6);
                        btn.disabled = false;
                        btn.innerHTML = '<i class="bi bi-geo-alt me-1"></i> Dapatkan Lokasi';
                    },
                    function() {
                        alert('Tidak dapat mengambil lokasi. Masukkan koordinat manual.');
                        btn.disabled = false;
                        btn.innerHTML = '<i class="bi bi-geo-alt me-1"></i> Dapatkan Lokasi';
                    },
                    { enableHighAccuracy: true, timeout: 10000 }
                );
            } else {
                btn.disabled = false;
                btn.innerHTML = '<i class="bi bi-geo-alt me-1"></i> Dapatkan Lokasi';
                alert('Geolokasi tidak didukung browser Anda.');
            }
        });
    });

    // ========== Dynamic Checkpoint Add/Remove ==========
    const checkpointsContainer = document.getElementById('checkpoints-container');
    if (checkpointsContainer) {
        let cpIndex = document.querySelectorAll('.checkpoint-row').length;

        document.getElementById('add-checkpoint')?.addEventListener('click', function() {
            cpIndex++;
            const row = document.createElement('div');
            row.className = 'checkpoint-row d-flex gap-2 align-items-end';
            row.innerHTML =
                '<div class="flex-grow-1">' +
                    '<label class="form-label small">Nama Checkpoint</label>' +
                    '<input type="text" name="checkpoint_name_' + cpIndex + '" class="form-control form-control-sm" placeholder="Contoh: Pos 1 - Puncak">' +
                '</div>' +
                '<div style="width:120px">' +
                    '<label class="form-label small">Latitude</label>' +
                    '<input type="number" step="any" name="checkpoint_lat_' + cpIndex + '" class="form-control form-control-sm" placeholder="-6.2">' +
                '</div>' +
                '<div style="width:120px">' +
                    '<label class="form-label small">Longitude</label>' +
                    '<input type="number" step="any" name="checkpoint_lng_' + cpIndex + '" class="form-control form-control-sm" placeholder="106.8">' +
                '</div>' +
                '<div>' +
                    '<button type="button" class="btn btn-outline-danger btn-sm remove-checkpoint">&times;</button>' +
                '</div>';
            checkpointsContainer.appendChild(row);
        });

        checkpointsContainer.addEventListener('click', function(e) {
            if (e.target.closest('.remove-checkpoint')) {
                e.target.closest('.checkpoint-row').remove();
            }
        });
    }

    // ========== Admin Tabs ==========
    document.querySelectorAll('.admin-tab-link').forEach(function(link) {
        link.addEventListener('click', function(e) {
            e.preventDefault();
            const target = this.dataset.tab;
            document.querySelectorAll('.tab-section').forEach(s => s.classList.remove('active'));
            document.querySelectorAll('.admin-tab-link').forEach(l => l.classList.remove('active'));
            document.getElementById('tab-' + target)?.classList.add('active');
            this.classList.add('active');
        });
    });

    // ========== Place Form — GPS + Auto-Detect ==========
    initPlaceForm();

}); // end DOMContentLoaded

// ========== Live Photo Preview ==========
// Attach to all inputs with class "preview-upload" (single file)
document.addEventListener('change', function(e) {
    const input = e.target;
    if (!input.classList.contains('preview-upload')) return;

    const previewId = input.dataset.preview;
    const container = document.getElementById(previewId);
    if (!container) return;

    const file = input.files[0];
    if (!file) { container.innerHTML = ''; return; }

    const img = document.createElement('img');
    img.style.maxWidth = '100%';
    img.style.height = '120px';
    img.style.objectFit = 'cover';
    img.style.borderRadius = '8px';
    img.style.border = '1px solid #dee2e6';
    container.innerHTML = '';
    container.appendChild(img);

    const reader = new FileReader();
    reader.onload = function(e) { img.src = e.target.result; };
    reader.readAsDataURL(file);
});

// ========== Live Photo Preview (Multiple Files) ==========
document.addEventListener('change', function(e) {
    const input = e.target;
    if (!input.classList.contains('preview-upload-multi')) return;

    const previewId = input.dataset.preview;
    const container = document.getElementById(previewId);
    if (!container) return;
    const previewLimit = parseInt(input.dataset.previewLimit || '3', 10);
    const placeholder = container.querySelector('.article-upload-placeholder, #preview-placeholder');
    const placeholderTemplate = placeholder ? placeholder.cloneNode(true) : null;

    if (input.files.length === 0) {
        container.innerHTML = '';
        if (placeholderTemplate) container.appendChild(placeholderTemplate);
        return;
    }

    container.innerHTML = '';
    const files = Array.from(input.files)
        .filter(function(file) { return file.type.startsWith('image/'); })
        .slice(0, previewLimit);

    if (files.length === 0) {
        if (placeholderTemplate) container.appendChild(placeholderTemplate);
        return;
    }

    files.forEach(function(file) {
        const frame = document.createElement('div');
        frame.className = 'article-upload-preview__item';

        const img = document.createElement('img');
        img.className = 'article-upload-preview__image';
        frame.appendChild(img);
        container.appendChild(frame);

        const reader = new FileReader();
        reader.onload = function(e) { img.src = e.target.result; };
        reader.readAsDataURL(file);
    });

    // Make the preview container clickable to re-open file dialog
    container.style.cursor = 'pointer';
    container.title = 'Klik untuk ganti foto';
    container.onclick = function() { input.click(); };
});

// ========== Avatar Preview ==========
function previewAvatar(input) {
    var container = document.getElementById('preview-avatar-area');
    if (!container || !input.files || !input.files[0]) return;

    var reader = new FileReader();
    reader.onload = function(e) {
        // Remove existing img or icon
        var existing = container.querySelector('img');
        if (existing) existing.remove();
        var icon = container.querySelector('i');
        if (icon) icon.remove();

        var img = document.createElement('img');
        img.id = 'avatar-preview-img';
        img.src = e.target.result;
        img.className = 'rounded-circle';
        img.style.width = '100%';
        img.style.height = '100%';
        img.style.objectFit = 'cover';
        container.appendChild(img);
    };
    reader.readAsDataURL(input.files[0]);
}

// Used by community/create.html for logo preview
function previewAvatarInArea(files, containerId) {
    var container = document.getElementById(containerId);
    if (!container || !files || !files[0]) return;

    var reader = new FileReader();
    reader.onload = function(e) {
        var existing = container.querySelector('img');
        if (existing) existing.remove();
        var icon = container.querySelector('i');
        if (icon) icon.remove();

        var img = document.createElement('img');
        img.src = e.target.result;
        img.className = 'rounded-circle';
        img.style.width = '100%';
        img.style.height = '100%';
        img.style.objectFit = 'cover';
        container.appendChild(img);
    };
    reader.readAsDataURL(files[0]);
}

// ========== GPS & Auto-Detect Location ==========

// Initialize place form — attach event listeners (called from DOMContentLoaded)
function initPlaceForm() {
    // GPS button
    var gpsBtn = document.getElementById('place-gps-btn');
    var gmapsInput = document.getElementById('place-gmaps-url');
    var detectBtn = document.getElementById('place-detect-btn');

    if (gpsBtn) {
        gpsBtn.addEventListener('click', function(e) {
            e.preventDefault();
            getPlaceGPS();
        });
    }

    if (gmapsInput) {
        // Auto-detect on paste or change
        gmapsInput.addEventListener('input', function() {
            clearTimeout(window._gmapsTimer);
            window._gmapsTimer = setTimeout(function() {
                autoDetectLocation();
            }, 800);
        });

        // Show detect button when field has value
        gmapsInput.addEventListener('input', function() {
            if (detectBtn) {
                detectBtn.style.display = this.value.trim() ? '' : 'none';
            }
        });

        // Initial check for pre-filled value
        if (gmapsInput.value.trim() && detectBtn) {
            detectBtn.style.display = '';
        }
    }

    if (detectBtn) {
        detectBtn.addEventListener('click', function(e) {
            e.preventDefault();
            autoDetectLocation();
        });
    }
}

function getPlaceGPS() {
    var btn = document.getElementById('place-gps-btn');
    var statusEl = document.getElementById('place-gps-status');
    var gmapsInput = document.getElementById('place-gmaps-url');

    if (!navigator.geolocation) {
        showPlaceStatus('Browser Anda tidak mendukung GPS.', 'warning');
        return;
    }

    if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner-border spinner-border-sm"></span>'; }

    navigator.geolocation.getCurrentPosition(
        function(pos) {
            var lat = pos.coords.latitude;
            var lng = pos.coords.longitude;
            document.getElementById('place-lat').value = lat;
            document.getElementById('place-lng').value = lng;
            if (gmapsInput) {
                gmapsInput.value = 'https://www.google.com/maps?q=' + lat + ',' + lng;
            }
            showPlaceStatus('<i class="bi bi-check-circle me-1"></i>Koordinat: ' + lat.toFixed(4) + ', ' + lng.toFixed(4), 'success');
            if (btn) { btn.disabled = false; btn.innerHTML = '<i class="bi bi-geo-alt-fill"></i>'; }
            // Show detect button
            var detectBtn = document.getElementById('place-detect-btn');
            if (detectBtn) detectBtn.style.display = '';
            autoDetectLocation();
        },
        function(err) {
            if (btn) { btn.disabled = false; btn.innerHTML = '<i class="bi bi-geo-alt-fill"></i>'; }
            var msg = 'Gagal: ';
            if (err.code === 1) msg += 'Akses lokasi ditolak — buka Settings > Privacy > Location Services';
            else if (err.code === 2) msg += 'Sinyal GPS tidak tersedia — coba di luar ruangan';
            else if (err.code === 3) msg += 'Waktu habis — coba lagi';
            else msg += (err.message || 'Error tidak diketahui');
            showPlaceStatus('<i class="bi bi-exclamation-triangle me-1"></i>' + msg, 'warning');
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
}

function showPlaceStatus(msg, type) {
    var statusEl = document.getElementById('place-gps-status');
    var textEl = document.getElementById('place-gps-text');
    if (!statusEl) return;
    statusEl.classList.remove('d-none', 'text-success', 'text-warning', 'text-danger');
    statusEl.classList.add('text-' + (type || 'success'));
    if (textEl) textEl.innerHTML = msg;
}

function autoDetectLocation() {
    var gmapsInput = document.getElementById('place-gmaps-url');
    var cityInput = document.getElementById('place-city');
    var spinner = document.getElementById('place-geo-spinner');
    var latEl = document.getElementById('place-lat');
    var lngEl = document.getElementById('place-lng');

    if (!gmapsInput || !cityInput) return;

    var gmapsValue = gmapsInput.value.trim();
    if (!gmapsValue) return;

    // Try parse lat,lng from URL
    var lat = parseFloat(latEl.value) || null;
    var lng = parseFloat(lngEl.value) || null;

    if (!lat || !lng) {
        // Format 1: /maps/place/.../@-6.5971,106.8060,17z
        var m = gmapsValue.match(/@(-?\d+\.\d+),(-?\d+\.\d+)/);
        // Format 2: ?q=-6.5971,106.8060
        if (!m) m = gmapsValue.match(/[?&]q=(-?\d+\.\d+),(-?\d+\.\d+)/);
        // Format 3: !3d-6.5971465!4d106.8060307 (data params)
        if (!m) m = gmapsValue.match(/!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)/);
        // Format 4: plain lat,lng
        if (!m) m = gmapsValue.match(/(-?\d+\.\d{4,}),\s*(-?\d+\.\d{4,})/);

        if (m) {
            lat = parseFloat(m[1]);
            lng = parseFloat(m[2]);
            if (latEl) latEl.value = lat;
            if (lngEl) lngEl.value = lng;
        }
    }

    if (!lat || !lng) {
        // No coordinates found in URL — try server-side resolution (follows goo.gl redirects)
        if (spinner) spinner.classList.remove('d-none');
        showPlaceStatus('<i class="bi bi-hourglass-split me-1"></i>Meresolve link pendek...', 'info');
        // Clear old values while resolving
        if (cityInput) cityInput.value = '';
        fetch('/places/api/geo/reverse?url=' + encodeURIComponent(gmapsValue) + '&_=' + Date.now())
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (spinner) spinner.classList.add('d-none');
                if (data.city && cityInput) cityInput.value = data.city;
                if (data.lat && latEl) latEl.value = data.lat;
                if (data.lng && lngEl) lngEl.value = data.lng;
                var addrInput = document.getElementById('place-address');
                if (addrInput && data.display_name && !addrInput.value.trim()) {
                    addrInput.value = data.display_name;
                }

                showPlaceMap(data.lat, data.lng);

                    showPlaceStatus('<i class="bi bi-check-circle me-1"></i>Kota terdeteksi', 'success');
            })
            .catch(function() {
                if (spinner) spinner.classList.add('d-none');
                showPlaceStatus('<i class="bi bi-exclamation-triangle me-1"></i>Koordinat tidak ditemukan — paste link panjang atau klik pin merah', 'warning');
            });
        return;
    }

    if (spinner) spinner.classList.remove('d-none');

    // Clear old values while loading
    if (cityInput) cityInput.value = '';

    fetch('/places/api/geo/reverse?lat=' + lat + '&lng=' + lng + '&_=' + Date.now())
        .then(function(r) { return r.json(); })
        .then(function(data) {
            if (spinner) spinner.classList.add('d-none');
            if (data.city && cityInput) {
                cityInput.value = data.city;
            }
            // Auto-fill address
            var addrInput = document.getElementById('place-address');
            if (addrInput && data.display_name && !addrInput.value.trim()) {
                addrInput.value = data.display_name;
            }

            showPlaceMap(lat, lng);
            showPlaceStatus('<i class="bi bi-check-circle me-1"></i>Kota terdeteksi', 'success');
        })
        .catch(function() {
            if (spinner) spinner.classList.add('d-none');
            showPlaceStatus('<i class="bi bi-exclamation-triangle me-1"></i>Gagal mendeteksi — isi manual', 'warning');
        });
}

function extractPlaceName(url) {
    // /maps/place/Nama+Tempat/@...
    var m = url.match(/maps\/place\/([^\/@?]+)/);
    if (m) return decodeURIComponent(m[1].replace(/\+/g, ' ')).replace(/\/+$/, '').trim();

    // ?q=Nama+Tempat (not coordinates)
    m = url.match(/[?&]q=([^&]+)/);
    if (m) {
        var q = decodeURIComponent(m[1].replace(/\+/g, ' '));
        if (!/^-?\d+\.\d+/.test(q)) return q.trim();
    }
    return '';
}


function showPlaceMap(lat, lng) {
    var container = document.getElementById('place-map-container');
    var iframe = document.getElementById('place-map-iframe');
    if (!container || !iframe || !lat || !lng) return;
    var src = 'https://www.google.com/maps?q=' + lat + ',' + lng + '&z=15&output=embed';
    iframe.src = src;
    container.classList.remove('d-none');
}

function showEventMap() {
    var container = document.getElementById('event-map-container');
    var iframe = document.getElementById('event-map-iframe');
    var finishInput = document.getElementById('event-finish-coord');
    var startInput = document.querySelector('[name="start_location"]');
    if (!container || !iframe || !finishInput) return;

    var val = finishInput.value.trim();
    if (!val) { container.classList.add('d-none'); return; }

    // Parse lat,lng from input (direct coord or Google Maps URL)
    var lat, lng;
    var m = val.match(/@(-?\d+\.\d+),(-?\d+\.\d+)/);
    if (!m) m = val.match(/[?&]q=(-?\d+\.\d+),(-?\d+\.\d+)/);
    if (!m) m = val.match(/!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)/);
    if (!m) m = val.match(/(-?\d+\.\d{3,}),\s*(-?\d+\.\d{3,})/);
    if (m) { lat = m[1]; lng = m[2]; }

    if (!lat || !lng) { container.classList.add('d-none'); return; }

    // Build src: direction from start_location if available, else point
    var src;
    var startVal = startInput ? startInput.value.trim() : '';
    if (startVal) {
        src = 'https://maps.google.com/maps?saddr=' + encodeURIComponent(startVal) + '&daddr=' + lat + ',' + lng + '&output=embed';
    } else {
        src = 'https://www.google.com/maps?q=' + lat + ',' + lng + '&z=15&output=embed';
    }

    iframe.src = src;
    container.classList.remove('d-none');
}
