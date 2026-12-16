/** Interface web do JEtracing. Geometria e G-code são calculados no servidor. */
const $ = (id) => document.getElementById(id);

class JEtracingApp {
    constructor() {
        this.shapes = [];
        this.gcode = '';
        this.filename = '';
        this.viewer = new Viewer($('cadCanvas'), (i, p) => this.onSelect(i, p));
        $('fileInput').addEventListener('change', (e) => this.upload(e.target.files[0]));
        $('generateBtn').addEventListener('click', () => this.generate());
        $('downloadBtn').addEventListener('click', () => this.download());
        $('zoomInBtn').addEventListener('click', () => this.viewer.zoom(1.2));
        $('zoomOutBtn').addEventListener('click', () => this.viewer.zoom(1 / 1.2));
        $('resetViewBtn').addEventListener('click', () => this.viewer.fit());
        $('progress').addEventListener('input', (e) => {
            this.viewer.progress = Number(e.target.value);
            this.viewer.draw();
        });
        $('entryBtn').addEventListener('click', () => this.edit((s) => { s.start_index = this.viewer.point; }));
        $('autoBtn').addEventListener('click', () => this.edit((s) => {
            s.start_index = s.exit_index = s.clockwise = null;
            $('direction').value = 'auto';
        }));
        $('removeBtn').addEventListener('click', () => {
            this.shapes.splice(this.viewer.selected, 1);
            this.viewer.selected = this.viewer.point = null;
            this.onSelect(null, null);
            this.invalidate(false);
        });
        $('direction').addEventListener('change', (e) => this.edit((s) => {
            s.clockwise = { auto: null, cw: true, ccw: false }[e.target.value];
        }));
        document.querySelectorAll('[data-setting]').forEach((el) => {
            el.addEventListener('input', () => {
                if (this.gcode) this.invalidate(true);
            });
        });
        document.querySelectorAll('.tab-btn').forEach((b) => {
            b.addEventListener('click', () => this.switchTab(b.dataset.tab));
        });
    }

    async request(url, options) {
        const response = await fetch(url, options);
        const data = await response.json();
        if (!data.success) throw new Error(data.error || 'Falha no servidor');
        return data;
    }

    async upload(file) {
        if (!file) return;
        const form = new FormData();
        form.append('file', file);
        this.setStatus('Abrindo o desenho...');
        try {
            const data = await this.request('/api/upload', { method: 'POST', body: form });
            this.shapes = data.shapes;
            this.filename = data.filename;
            this.viewer.selected = this.viewer.point = null;
            this.onSelect(null, null);
            this.invalidate(true);
            this.showWarnings(data.warnings);
            $('fileInfo').textContent = data.filename;
            this.setStatus(`${this.shapes.length} contorno(s) em ${data.filename}`, 'success');
        } catch (error) {
            this.setStatus(error.message, 'error');
        }
        $('fileInput').value = '';
    }

    settings() {
        const result = {};
        document.querySelectorAll('[data-setting]').forEach((el) => {
            result[el.dataset.setting] = el.type === 'checkbox' ? el.checked : el.value;
        });
        return result;
    }

    async generate() {
        this.setStatus('Calculando o trajeto...');
        try {
            const data = await this.request('/api/generate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ shapes: this.shapes, settings: this.settings(), filename: this.filename }),
            });
            this.gcode = data.gcode;
            $('gcodeOutput').textContent = data.gcode;
            $('lineCount').textContent = `${data.line_count} linhas`;
            $('downloadBtn').disabled = false;
            $('progress').disabled = false;
            $('progress').value = 1;
            this.viewer.show(data.contours, data.moves, true);
            this.showWarnings(data.warnings);
            const s = data.stats;
            const total = Math.round(s.seconds);
            this.setStatus(`Peça ${s.width.toFixed(1)} x ${s.height.toFixed(1)} mm | `
                + `tempo estimado ${Math.floor(total / 60)} min ${total % 60} s`, 'success');
        } catch (error) {
            this.setStatus(error.message, 'error');
        }
    }

    download() {
        const text = this.gcode.replace(/\n/g, '\r\n');
        const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
        const link = document.createElement('a');
        link.href = url;
        link.download = `${this.filename.replace(/\.[^.]+$/, '') || 'corte'}.tap`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    /** Descarta o G-code quando algo muda, para nunca baixar um desatualizado. */
    invalidate(fit) {
        this.gcode = '';
        $('gcodeOutput').textContent = 'Nenhum G-code gerado';
        $('lineCount').textContent = '0 linhas';
        $('downloadBtn').disabled = true;
        $('progress').disabled = true;
        $('generateBtn').disabled = !this.shapes.length;
        this.showWarnings([]);
        this.viewer.show(this.shapes, [], fit);
    }

    edit(change) {
        const shape = this.shapes[this.viewer.selected];
        if (!shape) return;
        const hadMoves = this.viewer.moves.length > 0;
        change(shape);
        this.invalidate(hadMoves);
    }

    onSelect(index, point) {
        $('pathControlSection').hidden = index === null;
        if (index === null) return;
        const shape = this.shapes[index];
        $('selectedShapeInfo').textContent = `Contorno ${index + 1} `
            + `(${shape.closed ? 'fechado' : 'aberto'}), ponto ${point + 1} de ${shape.points.length}`;
        $('direction').value = shape.clockwise == null ? 'auto' : (shape.clockwise ? 'cw' : 'ccw');
    }

    showWarnings(list) {
        $('warnings').replaceChildren(...list.map((text) => {
            const item = document.createElement('li');
            item.textContent = text;
            return item;
        }));
    }

    switchTab(name) {
        document.querySelectorAll('.tab-btn').forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
        $('canvasTab').classList.toggle('active', name === 'canvas');
        $('gcodeTab').classList.toggle('active', name === 'gcode');
    }

    setStatus(message, type = 'info') {
        $('statusBar').textContent = message;
        $('statusBar').style.backgroundColor = { error: '#c0392b', success: '#1e8449' }[type] || '#2c3e50';
    }
}

document.addEventListener('DOMContentLoaded', () => { window.jetracingApp = new JEtracingApp(); });
