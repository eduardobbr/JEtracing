/** Área de desenho: zoom, arraste, seleção e simulação do trajeto. */
const MOVE_COLORS = { cut: '#1f5fbf', lead: '#e67e22', out: '#1e9e57', tab: '#c2339b', travel: '#8e9aa6', rapid: '#c0a0d0' };

class Viewer {
    constructor(canvas, onSelect) {
        this.canvas = canvas;
        this.ctx = canvas.getContext('2d');
        this.onSelect = onSelect;
        this.contours = [];
        this.moves = [];
        this.times = [0];
        this.progress = 1;
        this.selected = null;
        this.point = null;
        this.scale = 1;
        this.ox = 0;
        this.oy = 0;
        canvas.addEventListener('mousedown', (e) => this.onDown(e));
        window.addEventListener('mousemove', (e) => this.onMove(e));
        window.addEventListener('mouseup', (e) => this.onUp(e));
        canvas.addEventListener('wheel', (e) => {
            e.preventDefault();
            const [x, y] = this.eventPoint(e);
            this.zoom(e.deltaY < 0 ? 1.1 : 1 / 1.1, x, y);
        }, { passive: false });
        this.draw();
    }

    show(contours, moves, fit) {
        this.contours = contours;
        this.moves = moves;
        this.progress = 1;
        // Instante em que cada movimento termina, em segundos.
        this.times = [0];
        for (const move of moves) this.times.push(this.times[this.times.length - 1] + move[3]);
        if (fit) this.fit(); else this.draw();
    }

    fit() {
        let box = [0, 0, 0, 0];
        if (!this.moves.length && this.contours.length) box = [Infinity, Infinity, -Infinity, -Infinity];
        const add = (x, y) => {
            box = [Math.min(box[0], x), Math.min(box[1], y), Math.max(box[2], x), Math.max(box[3], y)];
        };
        this.contours.forEach((c) => c.points.forEach((p) => add(p[0], p[1])));
        this.moves.forEach((m) => add(m[1], m[2]));
        const w = Math.max(box[2] - box[0], 1e-3);
        const h = Math.max(box[3] - box[1], 1e-3);
        this.scale = Math.min((this.canvas.width - 60) / w, (this.canvas.height - 60) / h);
        this.ox = this.canvas.width / 2 - (box[0] + box[2]) / 2 * this.scale;
        this.oy = this.canvas.height / 2 + (box[1] + box[3]) / 2 * this.scale;
        this.draw();
    }

    zoom(factor, x = this.canvas.width / 2, y = this.canvas.height / 2) {
        this.ox = x - (x - this.ox) * factor;
        this.oy = y - (y - this.oy) * factor;
        this.scale *= factor;
        this.draw();
    }

    /** Converte o mouse para pixels do canvas, que pode estar redimensionado. */
    eventPoint(e) {
        const r = this.canvas.getBoundingClientRect();
        return [(e.clientX - r.left) * this.canvas.width / r.width,
            (e.clientY - r.top) * this.canvas.height / r.height];
    }

    toScreen(p) {
        return [p[0] * this.scale + this.ox, this.oy - p[1] * this.scale];
    }

    onDown(e) {
        this.drag = this.eventPoint(e);
        this.moved = false;
    }

    onMove(e) {
        if (!this.drag) return;
        const [x, y] = this.eventPoint(e);
        const dx = x - this.drag[0];
        const dy = y - this.drag[1];
        if (!this.moved && Math.abs(dx) + Math.abs(dy) < 5) return;
        this.moved = true;
        this.ox += dx;
        this.oy += dy;
        this.drag = [x, y];
        this.draw();
    }

    onUp(e) {
        if (this.drag && !this.moved) this.pick(...this.eventPoint(e));
        this.drag = null;
    }

    pick(sx, sy) {
        const p = [(sx - this.ox) / this.scale, (this.oy - sy) / this.scale];
        let best = 12 / this.scale;
        this.selected = this.point = null;
        this.contours.forEach((c, index) => {
            const pts = c.closed ? [...c.points, c.points[0]] : c.points;
            for (let i = 1; i < pts.length; i++) {
                const [a, b] = [pts[i - 1], pts[i]];
                const dx = b[0] - a[0];
                const dy = b[1] - a[1];
                const size = dx * dx + dy * dy || 1e-18;
                const t = Math.min(Math.max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / size, 0), 1);
                const gap = Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
                if (gap < best) {
                    best = gap;
                    this.selected = index;
                }
            }
        });
        if (this.selected !== null) {
            let near = Infinity;
            this.contours[this.selected].points.forEach((q, i) => {
                const gap = Math.hypot(q[0] - p[0], q[1] - p[1]);
                if (gap < near) {
                    near = gap;
                    this.point = i;
                }
            });
        }
        this.onSelect(this.selected, this.point);
        this.draw();
    }

    line(points, color, width, dash = []) {
        this.ctx.beginPath();
        points.forEach((p, i) => {
            const [x, y] = this.toScreen(p);
            if (i) this.ctx.lineTo(x, y); else this.ctx.moveTo(x, y);
        });
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = width;
        this.ctx.setLineDash(dash);
        this.ctx.stroke();
        this.ctx.setLineDash([]);
    }

    dot(p, color, label = '', size = 5) {
        const [x, y] = this.toScreen(p);
        this.ctx.fillStyle = color;
        this.ctx.beginPath();
        this.ctx.arc(x, y, size, 0, 2 * Math.PI);
        this.ctx.fill();
        this.ctx.textAlign = 'center';
        this.ctx.font = '12px sans-serif';
        this.ctx.fillText(label, x, y - 10);
    }

    draw() {
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        if (!this.contours.length) return;
        this.contours.forEach((c, i) => {
            const pts = c.closed ? [...c.points, c.points[0]] : c.points;
            const chosen = i === this.selected;
            const base = this.moves.length ? '#c9d3dd' : '#2c3e50';
            this.line(pts, chosen ? '#e74c3c' : base, chosen ? 4 : 2);
        });
        this.drawMoves();
        this.dot([0, 0], '#555', 'X0 Y0');
        this.contours.forEach((c) => {
            if (c.start_index != null) this.dot(c.points[c.start_index], '#27ae60', 'ENTRADA');
        });
        if (this.selected !== null && this.point !== null) {
            this.dot(this.contours[this.selected].points[this.point], '#e74c3c');
        }
    }

    drawMoves() {
        if (!this.moves.length) return;
        const target = this.times[this.times.length - 1] * this.progress;
        let pos = [0, 0];
        let run = [pos];
        let kind = null;
        const pauses = [];
        const flush = () => {
            if (kind) this.line(run, MOVE_COLORS[kind], 2, kind === 'travel' || kind === 'rapid' ? [5, 4] : []);
        };
        for (let i = 0; i < this.moves.length && this.times[i] < target; i++) {
            const [next, x, y, seconds, pause] = this.moves[i];
            const moving = seconds - pause;
            const t = moving > 0 ? Math.min((target - this.times[i]) / moving, 1) : 1;
            if (pause > 0 && t === 1) pauses.push([x, y]);
            const end = [pos[0] + (x - pos[0]) * t, pos[1] + (y - pos[1]) * t];
            if (next !== kind) {
                flush();
                run = [pos];
                kind = next;
            }
            run.push(end);
            pos = end;
        }
        flush();
        pauses.forEach((p) => this.dot(p, '#c0392b', '', 2.5));
        this.dot(pos, '#e74c3c');
    }
}
