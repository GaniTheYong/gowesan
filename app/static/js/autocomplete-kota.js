/**
 * Autocomplete Kota & Provinsi Indonesia
 * Class: 'autocomplete-kota'      → dropdown 98 kota Indonesia
 * Class: 'autocomplete-provinsi'  → dropdown 38 provinsi Indonesia
 * Trigger: dropdown muncul setelah user ketik 3 karakter.
 */
document.addEventListener('DOMContentLoaded', function() {
    const cityInputs = document.querySelectorAll('.autocomplete-kota');
    const provinceInputs = document.querySelectorAll('.autocomplete-provinsi');

    function setupAutocomplete(inputs, dataList) {
        if (!inputs.length || !dataList.length) return;

        inputs.forEach(input => {
            const wrapper = document.createElement('div');
            wrapper.style.position = 'relative';
            input.parentNode.insertBefore(wrapper, input);
            wrapper.appendChild(input);

            const dropdown = document.createElement('div');
            dropdown.className = 'list-group shadow-sm';
            dropdown.style.cssText = 'position:absolute;z-index:1050;width:100%;max-height:200px;overflow-y:auto;display:none';
            wrapper.appendChild(dropdown);

            let hideTimer = null;

            input.addEventListener('input', function() {
                const val = this.value.trim().toLowerCase();
                dropdown.innerHTML = '';
                if (val.length < 3) { dropdown.style.display = 'none'; return; }

                const matches = dataList.filter(c => c.toLowerCase().includes(val)).slice(0, 8);
                if (!matches.length) { dropdown.style.display = 'none'; return; }

                matches.forEach(c => {
                    const a = document.createElement('a');
                    a.className = 'list-group-item list-group-item-action py-1 px-2 small text-dark';
                    a.href = 'javascript:void(0)';
                    a.style.backgroundColor = '#fff';
                    a.style.color = '#212529';
                    a.textContent = c;
                    // Use mousedown/touchstart so it fires before blur/click-outside
                    a.addEventListener('mousedown', function(e) {
                        e.preventDefault();
                        e.stopPropagation();
                        input.value = c;
                        dropdown.style.display = 'none';
                        input.focus();
                    });
                    a.addEventListener('touchstart', function(e) {
                        e.preventDefault();
                        e.stopPropagation();
                        input.value = c;
                        dropdown.style.display = 'none';
                        input.focus();
                    });
                    dropdown.appendChild(a);
                });
                dropdown.style.display = 'block';
            });

            // Hide dropdown on outside interaction (with small delay for mobile)
            document.addEventListener('click', function(e) {
                if (!wrapper.contains(e.target)) {
                    dropdown.style.display = 'none';
                }
            });
            document.addEventListener('touchend', function(e) {
                if (!wrapper.contains(e.target)) {
                    clearTimeout(hideTimer);
                    hideTimer = setTimeout(function() {
                        dropdown.style.display = 'none';
                    }, 200);
                }
            });

            // Keep dropdown visible when input gets focus and has value
            input.addEventListener('focus', function() {
                const val = this.value.trim();
                if (val.length >= 3 && dropdown.children.length > 0) {
                    dropdown.style.display = 'block';
                }
            });
        });
    }

    // Fetch & setup after data loaded
    if (cityInputs.length) {
        fetch('/static/js/cities.json')
            .then(r => r.json())
            .then(data => setupAutocomplete(cityInputs, data))
            .catch(err => console.error('Gagal load cities.json:', err));
    }

    if (provinceInputs.length) {
        fetch('/static/js/provinces.json')
            .then(r => r.json())
            .then(data => setupAutocomplete(provinceInputs, data))
            .catch(err => console.error('Gagal load provinces.json:', err));
    }
});
