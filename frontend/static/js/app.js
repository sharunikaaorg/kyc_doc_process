// KYC Flow — frontend

class KYCProcessor {
    constructor() {
        this.selectedFile = null;
        this.processing = false;
        this.lastResult = null;

        this.dropZone = document.getElementById('drop-zone');
        this.fileInput = document.getElementById('file-input');
        this.progressBar = document.getElementById('progress-bar');

        this.initializeEventListeners();
        this.setupDropZone();
    }

    initializeEventListeners() {
        this.fileInput.addEventListener('change', (e) => {
            this.handleFileSelect(e.target.files[0]);
        });

        const browse = document.getElementById('btn-browse');
        if (browse) {
            browse.addEventListener('click', (e) => {
                e.stopPropagation();
                this.fileInput.click();
            });
        }

        const focusBtn = document.getElementById('btn-focus-upload');
        if (focusBtn) {
            focusBtn.addEventListener('click', () => this.dropZone.focus());
        }

        const copyBtn = document.getElementById('btn-copy-json');
        if (copyBtn) {
            copyBtn.addEventListener('click', () => this.copyLastResult());
        }

        window.resetForm = () => this.resetForm();
        window.clearFile = () => this.clearFile();
        window.processDocument = () => this.processDocument();

        document.addEventListener('paste', (e) => this.onPaste(e));

        this.dropZone.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                if (!this.selectedFile) this.fileInput.click();
            }
        });
    }

    onPaste(e) {
        const active = document.activeElement;
        if (active !== this.dropZone && !this.dropZone.contains(active)) return;

        const items = e.clipboardData?.items;
        if (!items) return;

        for (let i = 0; i < items.length; i++) {
            const item = items[i];
            if (item.kind === 'file') {
                const file = item.getAsFile();
                if (file && file.type.startsWith('image/')) {
                    e.preventDefault();
                    this.handleFileSelect(file);
                    this.showToast('Image pasted from clipboard');
                    break;
                }
            }
        }
    }

    showToast(message) {
        const toast = document.getElementById('toast');
        if (!toast) return;
        toast.textContent = message;
        toast.classList.remove('hidden');
        toast.classList.add('toast--show');
        clearTimeout(this._toastTimer);
        this._toastTimer = setTimeout(() => {
            toast.classList.remove('toast--show');
            setTimeout(() => toast.classList.add('hidden'), 350);
        }, 2200);
    }

    setupDropZone() {
        const dz = this.dropZone;

        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach((eventName) => {
            dz.addEventListener(eventName, this.preventDefaults, false);
            document.body.addEventListener(eventName, this.preventDefaults, false);
        });

        ['dragenter', 'dragover'].forEach((eventName) => {
            dz.addEventListener(eventName, () => dz.classList.add('drag-over'), false);
        });

        ['dragleave', 'drop'].forEach((eventName) => {
            dz.addEventListener(eventName, () => dz.classList.remove('drag-over'), false);
        });

        dz.addEventListener('drop', (e) => {
            const files = e.dataTransfer?.files;
            if (files?.length) this.handleFileSelect(files[0]);
        });

        dz.addEventListener('click', (e) => {
            if (e.target.closest('#file-preview')) return;
            if (e.target.closest('#btn-browse')) return;
            if (e.target.closest('.btn-icon-only')) return;
            if (!this.selectedFile) this.fileInput.click();
        });
    }

    preventDefaults(e) {
        e.preventDefault();
        e.stopPropagation();
    }

    handleFileSelect(file) {
        if (!file) return;

        const allowedTypes = [
            'application/pdf',
            'image/png',
            'image/jpeg',
            'image/jpg',
            'image/tiff',
            'image/tif',
        ];
        const allowedExtensions = ['.pdf', '.png', '.jpg', '.jpeg', '.tiff', '.tif'];
        const ext = file.name ? file.name.slice(file.name.lastIndexOf('.')).toLowerCase() : '';
        if (!allowedTypes.includes(file.type) && !allowedExtensions.includes(ext)) {
            this.showError(
                'Unsupported format',
                'Use PDF, PNG, JPG, or TIFF.'
            );
            return;
        }

        const maxSize = 10 * 1024 * 1024;
        if (file.size > maxSize) {
            this.showError(
                'File too large',
                `Max 10 MB. Yours is ${this.formatFileSize(file.size)}.`
            );
            return;
        }

        this.selectedFile = file;
        this.showFilePreview(file);
    }

    showFilePreview(file) {
        const content = this.dropZone.querySelector('.drop-zone-content');
        const preview = document.getElementById('file-preview');

        document.getElementById('file-name').textContent = file.name;
        document.getElementById('file-size').textContent = this.formatFileSize(file.size);

        content.classList.add('hidden');
        preview.classList.remove('hidden');
        this.dropZone.classList.add('has-file');
    }

    clearFile() {
        this.selectedFile = null;
        const content = this.dropZone.querySelector('.drop-zone-content');
        const preview = document.getElementById('file-preview');

        preview.classList.add('hidden');
        content.classList.remove('hidden');
        this.dropZone.classList.remove('has-file');
        this.fileInput.value = '';
        this.hideResults();
    }

    async processDocument() {
        if (!this.selectedFile || this.processing) return;

        this.processing = true;
        this.lastResult = null;
        this.showProgress();
        this.hideResults();

        const formData = new FormData();
        formData.append('file', this.selectedFile);

        try {
            this.updateProgress(18, 'Uploading…');

            const response = await fetch('/api/v1/kyc/process', {
                method: 'POST',
                body: formData,
            });

            this.updateProgress(55, 'Classifying & extracting…');

            const result = await response.json();

            this.updateProgress(88, 'Validating & masking…');
            await new Promise((r) => setTimeout(r, 320));

            this.updateProgress(100, 'Done');

            if (response.ok && !result.error) {
                this.lastResult = result;
                this.showSuccess(result);
            } else {
                this.showError(
                    result.error || 'Processing failed',
                    result.error_detail || 'Unexpected response from server.'
                );
            }
        } catch (error) {
            console.error('Processing error:', error);
            this.showError(
                'Network error',
                'Could not reach the API. Is the server running?'
            );
        } finally {
            this.processing = false;
            this.hideProgress();
        }
    }

    showProgress() {
        document.getElementById('progress-container').classList.remove('hidden');
        this.progressBar.classList.add('progress-fill--striped');
        this.updateProgress(0, 'Starting…');
    }

    updateProgress(percent, text) {
        this.progressBar.style.width = `${percent}%`;
        document.getElementById('progress-text').textContent = text;
    }

    hideProgress() {
        setTimeout(() => {
            document.getElementById('progress-container').classList.add('hidden');
            this.progressBar.classList.remove('progress-fill--striped');
            this.progressBar.style.width = '0%';
        }, 900);
    }

    showSuccess(result) {
        const container = document.getElementById('results-container');
        const successCard = document.getElementById('success-result');

        const docType = document.getElementById('doc-type');
        docType.textContent = this.formatDocumentType(result.document_type);
        docType.className = `doc-type-badge doc-type-${result.document_type}`;

        const confidencePercent = Math.round((result.confidence || 0) * 100);
        const confidenceBar = document.getElementById('confidence-bar');
        const confidenceText = document.getElementById('confidence-text');

        confidenceBar.style.width = `${confidencePercent}%`;
        confidenceBar.className = 'confidence-fill';
        confidenceText.textContent = `${confidencePercent}%`;

        if (confidencePercent >= 90) {
            confidenceBar.classList.add('confidence-fill--high');
            confidenceText.className = 'confidence-value confidence-high';
        } else if (confidencePercent >= 70) {
            confidenceBar.classList.add('confidence-fill--mid');
            confidenceText.className = 'confidence-value confidence-medium';
        } else {
            confidenceBar.classList.add('confidence-fill--low');
            confidenceText.className = 'confidence-value confidence-low';
        }

        const maskedPill = document.getElementById('masked-pill');
        if (maskedPill) {
            maskedPill.textContent = result.masked ? 'Yes' : 'No';
        }

        this.displayExtractedFields(result.fields, result.masked);
        this.displayFieldConfidence(result.field_level_scores || {});

        if (result.extraction_warnings?.length > 0) {
            this.displayWarnings(result.extraction_warnings);
        } else {
            document.getElementById('warnings-section').classList.add('hidden');
        }

        container.classList.remove('hidden');
        successCard.classList.remove('hidden');
        successCard.classList.add('fade-in');

        container.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    async copyLastResult() {
        if (!this.lastResult) {
            this.showToast('Nothing to copy yet');
            return;
        }
        try {
            await navigator.clipboard.writeText(
                JSON.stringify(this.lastResult, null, 2)
            );
            this.showToast('JSON copied');
        } catch {
            this.showToast('Copy failed — select manually');
        }
    }

    showError(error, detail = '') {
        const container = document.getElementById('results-container');
        const errorCard = document.getElementById('error-result');

        document.getElementById('error-message').textContent = error;
        document.getElementById('error-detail').textContent = detail;

        container.classList.remove('hidden');
        errorCard.classList.remove('hidden');
        errorCard.classList.add('fade-in');

        this.dropZone.classList.add('error-shake');
        setTimeout(() => this.dropZone.classList.remove('error-shake'), 450);
    }

    displayExtractedFields(fields, masked) {
        const container = document.getElementById('extracted-fields');
        container.innerHTML = '';

        for (const [key, value] of Object.entries(fields || {})) {
            if (value !== null && value !== undefined && value !== '') {
                const fieldDiv = document.createElement('div');
                fieldDiv.className = 'field-item';

                const isAadhaar = key === 'aadhaar_number';
                const valueClass =
                    masked && isAadhaar ? 'field-value masked' : 'field-value';

                fieldDiv.innerHTML = `
                    <div class="field-label">
                        ${this.formatFieldName(key)}
                        ${
                            masked && isAadhaar
                                ? '<i class="fas fa-shield-halved" style="margin-left:6px;color:var(--warn)" title="Masked"></i>'
                                : ''
                        }
                    </div>
                    <div class="${valueClass}">${this.formatFieldValue(key, value)}</div>
                `;

                container.appendChild(fieldDiv);
            }
        }

        if (!container.children.length) {
            container.innerHTML =
                '<p class="empty-hint">No fields returned — try a clearer scan.</p>';
        }
    }

    displayFieldConfidence(confidence) {
        const container = document.getElementById('field-confidence');
        container.innerHTML = '';

        const entries = Object.entries(confidence || {});
        if (!entries.length) {
            container.innerHTML =
                '<p class="empty-hint">No per-field scores in this response.</p>';
            return;
        }

        for (const [field, score] of entries) {
            const scorePercent = Math.round((score || 0) * 100);
            let pctClass = 'score-row__pct--low';
            let fillClass = 'score-bar__fill--low';
            if (scorePercent >= 90) {
                pctClass = 'score-row__pct--high';
                fillClass = 'score-bar__fill--high';
            } else if (scorePercent >= 70) {
                pctClass = 'score-row__pct--mid';
                fillClass = 'score-bar__fill--mid';
            }

            const row = document.createElement('div');
            row.className = 'score-row';
            row.innerHTML = `
                <div class="score-row__top">
                    <span class="score-row__name">${this.formatFieldName(field)}</span>
                    <span class="score-row__pct ${pctClass}">${scorePercent}%</span>
                </div>
                <div class="score-bar">
                    <div class="score-bar__fill ${fillClass}" style="width:${scorePercent}%"></div>
                </div>
            `;
            container.appendChild(row);
        }
    }

    displayWarnings(warnings) {
        const container = document.getElementById('warnings-list');
        const section = document.getElementById('warnings-section');

        container.innerHTML = '';

        warnings.forEach((warning) => {
            const div = document.createElement('div');
            div.className = 'warning-item';
            div.innerHTML = `
                <i class="fas fa-triangle-exclamation"></i>
                <span>${this.formatWarning(warning)}</span>
            `;
            container.appendChild(div);
        });

        section.classList.remove('hidden');
    }

    hideResults() {
        document.getElementById('results-container').classList.add('hidden');
        document.getElementById('success-result').classList.add('hidden');
        document.getElementById('error-result').classList.add('hidden');
    }

    resetForm() {
        this.clearFile();
        this.hideResults();
        this.hideProgress();
        this.processing = false;
        this.lastResult = null;
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    formatFileSize(bytes) {
        if (bytes === 0) return '0 B';
        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return `${parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`;
    }

    formatDocumentType(type) {
        const types = {
            aadhaar: 'Aadhaar',
            pan: 'PAN',
            voter_id: 'Voter ID',
            driving_licence: 'Driving licence',
            passport: 'Passport',
        };
        return types[type] || type || 'Unknown';
    }

    formatFieldName(field) {
        return field.replace(/_/g, ' ').replace(/\b\w/g, (l) => l.toUpperCase());
    }

    formatFieldValue(key, value) {
        if (Array.isArray(value)) return value.join(', ');

        if (
            ['dob', 'valid_from', 'valid_until', 'expiry_date'].includes(key)
        ) {
            try {
                return new Date(value).toLocaleDateString('en-IN');
            } catch {
                return value;
            }
        }

        return value;
    }

    formatWarning(warning) {
        const map = {
            low_scan_quality_overall:
                'Low scan quality — results may be less reliable.',
            pan_format_invalid: 'PAN format looks invalid.',
            aadhaar_luhn_failed: 'Aadhaar checksum failed.',
            dl_expired: 'Driving licence appears expired.',
            mrz_checksum_failed: 'Passport MRZ checksum failed.',
            field_unreadable: 'Some fields could not be read.',
        };

        if (warning.startsWith('low_scan_quality_on_')) {
            const field = warning
                .replace('low_scan_quality_on_', '')
                .replace(/_/g, ' ');
            return `Low OCR confidence on ${field}.`;
        }

        return (
            map[warning] ||
            warning.replace(/_/g, ' ').replace(/\b\w/g, (l) => l.toUpperCase())
        );
    }
}

document.addEventListener('DOMContentLoaded', () => {
    new KYCProcessor();
});
