"""Live readout for the current launch and a shareable numeric report."""
import json
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QCheckBox, QGridLayout, QHBoxLayout,
                               QLabel, QTextEdit, QWidget)


class Plot(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(110)
        self.rows = []

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor('#111d28'))
        w, h = self.width()-62, self.height()-24
        cap = max([60] + [row['fps'] or 0 for row in self.rows])
        for y, label in [(12, round(cap)), (12+h/2, round(cap/2)), (12+h, 0)]:
            p.setPen(QColor('#364a60'))
            p.drawLine(QPointF(46,y),QPointF(w+46,y))
            p.setPen(QColor('#aec4d9'))
            p.drawText(QPointF(8,y+4),str(label))
        if not any(row['fps'] is not None for row in self.rows):
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, 'Waiting for frame samples')
        previous = None
        p.setPen(QPen(QColor('#84f1b1'),2))
        for i,row in enumerate(self.rows):
            if row['fps'] is None:
                previous = None
                continue
            point = QPointF(46+w*(60-len(self.rows)+i)/59,12+h*(1-row['fps']/cap))
            if previous is not None:
                p.drawLine(previous,point)
            else:
                p.drawPoint(point)
            previous = point
        p.end()


class Dashboard:
    def __init__(self, window):
        self.window = window
        self.app = window.launcher
        box = window.page('Live Diagnostics V3', 'Monitor one game session locally. No uploads. Reports omit names, addresses, chat and file paths.')
        self.enable = QCheckBox('Record diagnostics on the next Play or Join')
        self.enable.toggled.connect(lambda checked: setattr(self.app,'record_next',checked))
        box.addWidget(self.enable)
        help_text = QLabel('Enable before launching. Frame tracing can reduce FPS. Leave the launcher open. '
                           'The report updates every five seconds and keeps the last 300 samples.')
        help_text.setWordWrap(True)
        help_text.setObjectName('muted')
        box.addWidget(help_text)
        self.status = QLabel('Ready')
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        grid = QGridLayout()
        self.cards = {}
        for index,(key,title,unit) in enumerate([
                ('fps','Frame rate',' FPS'), ('frame_max_ms','Longest frame',' ms'),
                ('local_tick_max_ms','Local server tick · max',' ms'),
                ('cpu_pct','Game CPU','%'), ('gpu_peak_engine_pct','Busiest game GPU engine','%'),
                ('ram_mib','Game RAM',' MiB')]):
            card = QLabel()
            card.setStyleSheet('background:#14232f; border:1px solid #2f4357; border-radius:8px; padding:10px;')
            grid.addWidget(card,index//3,index%3)
            self.cards[key] = card,title,unit
        box.addLayout(grid)
        self.plot = Plot()
        box.addWidget(QLabel('Frame rate   ·   Last 60 samples'))
        box.addWidget(self.plot)
        self.events = QTextEdit()
        self.events.setReadOnly(True)
        self.events.setMinimumHeight(84)
        self.events.setPlaceholderText('Mod loading, frame spikes, server delays and connection events appear here.')
        box.addWidget(self.events,1)
        row = QHBoxLayout()
        self.copy = window.button(row,'Copy report',self.copy_report)
        window.button(row,'Open reports folder',lambda: window.open_path(self.app.state/'diagnostics'))
        window.button(row,'View game log',self.show_log)
        box.addLayout(row)
        self.refresh()

    def copy_report(self):
        QApplication.clipboard().setText(json.dumps(self.app.monitor.report(),indent=2))
        self.window.statusBar().showMessage('Diagnostics copied. Review before sharing.',5000)

    def show_log(self):
        self.window.navigate(0)
        self.window.run_tabs.setCurrentWidget(self.window.live_log)

    def refresh(self):
        monitor = getattr(self.app,'monitor',None)
        self.enable.setEnabled(not self.window.busy())
        if self.enable.isChecked() and not getattr(self.app,'record_next',False):
            self.enable.setChecked(False)
        self.copy.setEnabled(monitor is not None)
        data = monitor.report() if monitor else {}
        rows = data.get('samples',[])
        current = rows[-1] if rows else {}
        for key,(label,title,unit) in self.cards.items():
            value = current.get(key)
            label.setText(title+'<br><b style="color:#84f1b1;font-size:19px">'+
                          ('—' if value is None else f'{value:g}{unit}')+'</b>')
        self.plot.rows = rows[-60:]
        self.plot.update()
        if not monitor:
            self.status.setText('Monitoring off for this game' if self.app.child else
                                'Ready   ·   A dash means no measurement is available')
            return
        code = data['exit_code']
        text = data['status'] + (f' ({code})' if code is not None else '')
        if self.app.child and not getattr(self.app,'recording',False):
            text = 'Previous session · current game is not monitored'
        self.status.setText(f"{text}   ·   {data['source']}   ·   {current.get('seconds',0):.0f} s   {data['warning']}")
        notes = []
        for labels in [('engine', 'transport', 'render_distance', 'simulation_distance'),
                       ('frame_p95_ms', 'action_ack_p95_ms', 'net_depth_max', 'pending', 'oldest_pending_ms')]:
            line = '   ·   '.join(f"{k.replace('_',' ')} {current[k]}" for k in labels if k in current)
            if line:
                notes.append(line)
        for row in reversed(rows):
            parts = [f'{key} ×{count}' for key,count in row['events'].items()]
            if row['action_ack_max_ms'] is not None:
                parts.append(f"Action acknowledgement {row['action_ack_max_ms']} ms")
            if parts:
                notes.append(f"{row['seconds']:6.1f}s   " + '   ·   '.join(parts))
            if len(notes)>=30:
                break
        content = '\n'.join(notes)
        if self.events.toPlainText()!=content:
            self.events.setPlainText(content)
