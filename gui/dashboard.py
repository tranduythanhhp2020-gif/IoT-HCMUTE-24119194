import csv
import time
from services.room import Rooms
from models.inference import current_report
from services.storage import append_csv
from config import STORE, FOLDER
from datetime import datetime
from PyQt6.QtGui import QLinearGradient, QDesktopServices
from queue import Queue
from threading import Thread

import numpy as np
from PyQt6.QtCore import QUrl, QTimer, QSaveFile, QIODevice
from PyQt6.QtGui import QPainter, QPixmap, QColor
from PyQt6.QtWidgets import QMainWindow, QFileDialog, QMessageBox

from config import HERE, RESULTS, VN, UNITS, SAMPLES
from gui.controls import Controls
from gui.charts import prepare, draw
from models.forecast import save_predictions, load_report, train, export_forecast, scores
from services import feed
from services.storage import read_json
from sources.open_meteo import hour_text
from ui_hcmute import Ui_Dashboard


class Dashboard(QMainWindow):
    def __init__(self, firebase=None):
        super().__init__()
        u = self.ui = Ui_Dashboard()
        u.setupUi(self)
        self.firebase = firebase
        u.firebaseStatusBar.setVisible(firebase is not None)
        if firebase is not None:
            u.firebaseStatusBar.showMessage(firebase.status)
            self.firebase_timer = QTimer(self)
            self.firebase_timer.timeout.connect(self.sync_firebase)
            self.firebase_timer.start(5000)
        u.lblLogo.setPixmap(QPixmap(str(HERE/'assets/logo.svg')))
        self.wall = QPixmap(str(HERE/'assets/background.png'))
        self.controls = Controls(u)
        self.pages = [u.btnMonitor, u.btnForecast, u.btnAnalysis]
        self.keys = ['Temp','Humidity','CO']
        self.queue = Queue()
        self.page = 0
        self.live = None
        self.error = ''
        self.rooms = None
        self.calculated = {}
        self.report_error = ""
        self.last_second = 0
        self.busy = False
        self.samples = [read_json(SAMPLES/f'du_bao_{i}.json') for i in range(1,4)]
        self.reports = [load_report(i) for i in range(3)]
        for i, report in enumerate(self.reports):
            if report['origin'] == 'sample':
                self.samples[i] = report
        self.limits = []
        self.plots = []
        for i,key in enumerate(self.keys):
            limit = getattr(u, 'limit'+key)
            limit.setSuffix(' '+UNITS[i])
            limit.setDecimals(3 if i==2 else 1)
            limit.setSingleStep(0.1 if i==2 else 1)
            limit.valueChanged.connect(self.refresh_data)
            self.limits.append(limit)
            plot = getattr(u, 'plot'+key)
            prepare(plot,i)
            self.plots.append(plot)
            self.pages[i].clicked.connect(lambda _, index=i: self.switch(index))
        u.cboSite.setCurrentIndex(1)
        u.cboSite.currentIndexChanged.connect(self.refresh_data)
        u.cboSource.currentIndexChanged.connect(self.source_changed)
        u.btnData.clicked.connect(self.open_data)
        u.btnExport.clicked.connect(self.export)
        u.btnPause.clicked.connect(self.pause)
        u.btnTrain.clicked.connect(self.learn)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.request)
        self.poll.start(300000)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(300)
        self.tick()
        u.cboSource.setCurrentIndex(1)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#c5def6'))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        h = self.height()
        w = int(h*self.wall.width()/self.wall.height())
        start = int(self.width()*.924-w*.505)
        p.drawPixmap(start,0,w,h,self.wall)
        fade = QLinearGradient(start,0,start+w*.42,0)
        fade.setColorAt(0,QColor('#c5def6'))
        fade.setColorAt(1,QColor(197,222,246,0))
        p.fillRect(start,0,int(w*.42),h,fade)
        p.fillRect(self.rect(), QColor(230,244,255,48))
        p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self,'controls'):
            QTimer.singleShot(0,self.controls.refresh)

    def switch(self, index):
        self.page = index
        self.refresh_data()

    def source_changed(self):
        self.error = ''
        self.live = None
        self.calculated.clear()
        if self.ui.cboSource.currentIndex()==2:
            self.rooms = Rooms()
            self.last_second = int(time.time())
        self.ui.btnPause.setChecked(False)
        self.pause(False)

    def pause(self, paused):
        self.ui.btnPause.setText('Tiếp tục' if paused else 'Tạm dừng')
        if not paused:
            self.request()
        self.refresh_data()

    def request(self):
        if self.busy or self.ui.cboSource.currentIndex()!=1 or self.ui.btnPause.isChecked():
            return
        self.busy = True
        self.refresh_data()
        Thread(target=feed.fetch,args=(self.queue,),daemon=True).start()

    def learn(self):
        self.ui.btnTrain.setEnabled(False)
        self.ui.btnTrain.setText('Đang học…')
        Thread(target=train,args=(self.ui.cboSite.currentIndex(),
              not self.ui.cboSource.currentIndex(),self.queue),daemon=True).start()

    def sync_firebase(self):
        source = self.ui.cboSource.currentIndex()
        key = 'sim' if source == 2 else 'open-meteo'
        sites = None
        if not self.ui.btnPause.isChecked():
            if source == 1:
                sites = self.live
            elif source == 2:
                sites = self.rooms.history
        message = self.firebase.send(key, sites)
        if sites is None and not self.firebase.pending:
            message = 'Firebase · Tạm dừng' if self.ui.btnPause.isChecked() else 'Firebase · Chờ dữ liệu đang chạy'
        self.ui.firebaseStatusBar.showMessage(message)

    def tick(self):
        now = datetime.now(VN)
        day = ['Thứ Hai','Thứ Ba','Thứ Tư','Thứ Năm','Thứ Sáu','Thứ Bảy','Chủ nhật'][now.weekday()]
        self.ui.lblClock.setText(f'{now:%H:%M:%S} · {day}, {now:%d/%m/%Y}')
        stamp = int(time.time())
        if self.ui.cboSource.currentIndex()==2 and not self.ui.btnPause.isChecked() and stamp>self.last_second:
            self.last_second = stamp
            self.rooms.step(self.ui.cboSite.currentIndex(), self.controls.outputs(), stamp)
            if self.page == 0:
                self.refresh_data()
            else:
                for i, limit in enumerate(self.limits):
                    self.controls.triggered[i] = self.rooms.history[self.ui.cboSite.currentIndex()][-1][1][i] > limit.value()
                self.controls.refresh()
            try:
                records = [feed.row(r[-1][0],i,r[-1][1]) for i,r in enumerate(self.rooms.history)]
                append_csv(STORE/'sim.csv', feed.HEADER, records)
            except OSError:
                self.ui.lblInfo.setText('Lỗi ghi sim.csv · đóng Excel và kiểm tra quyền ghi')
        while not self.queue.empty():
            kind,*args = self.queue.get()
            if kind in ('sites','network'):
                self.busy = False
                if self.ui.btnPause.isChecked() or self.ui.cboSource.currentIndex()!=1:
                    continue
                self.error = '' if kind=='sites' else args[0]
                self.live = args[0] if kind=='sites' else None
                self.calculated.clear()
                self.ui.cboSource.setToolTip(self.error)
                if self.live:
                    self.update_reports()
                self.refresh_data()
                if self.live:
                    try:
                        feed.log_sites(self.live)

                    except OSError as exc:
                        QMessageBox.warning(self,'Lỗi lưu CSV',str(exc))
            elif kind == 'progress':
                self.ui.btnTrain.setToolTip(args[1])
            else:
                self.ui.btnTrain.setEnabled(True)
                self.ui.btnTrain.setText('Học lại')
                self.ui.btnTrain.setToolTip('')
                if kind=='done':
                    if args[1]['origin']=='sample':
                        self.samples[args[0]] = args[1]
                    self.reports[args[0]] = args[1]
                    self.calculated.clear()
                    if self.live:
                        self.update_reports()
                    self.refresh_data()
                else:
                    QMessageBox.warning(self,'Học LSTM','Kiểm tra kết nối và CAI_ML.cmd.\n'+args[1])

    def update_reports(self):
        self.report_error = ''
        for site, rows in enumerate(self.live):
            try:
                report = current_report(site, rows, self.reports[site])
            except ValueError:
                continue
            self.calculated[site] = report
            try:
                save_predictions(RESULTS / report['origin'], report)
            except OSError as exc:
                self.report_error = str(exc)

    def refresh_data(self):
        u = self.ui
        site = u.cboSite.currentIndex()
        source = u.cboSource.currentIndex()
        sample = self.samples[site]
        report = sample
        warning = ''
        if source == 0:
            rows = [(sample['cutoff']+(j-71)*3600,v) for j,v in enumerate(sample['history'])]
            origin = 'Mẫu tĩnh · ngoài trời'
        elif source == 2:
            rows = self.rooms.history[site]
            origin = 'Mô phỏng phòng · 1 giây'
        else:
            origin = 'Ngoài trời · theo giờ'
            rows = self.live[site] if self.live else []
            if rows:
                try:
                    if site not in self.calculated:
                        self.calculated[site] = current_report(site,rows,self.reports[site])
                    report = self.calculated[site]
                except ValueError as exc:
                    warning = str(exc)
            elif self.error:
                warning = 'Lỗi API · chọn Giả lập hoặc Mẫu ngoại tuyến'
            else:
                warning = 'Đang tải Open-Meteo…'
        self.report = report
        self.rows = list(rows if source==2 else rows[-7:])
        for j,btn in enumerate(self.pages):
            btn.setChecked(self.page==j)
        u.btnTrain.setVisible(self.page!=0 and source!=2)
        u.btnPause.setVisible(self.page==0)
        u.btnPause.setEnabled(source!=0)
        if self.page:
            origin = 'LSTM · mẫu ngoại tuyến' if report['origin']=='sample' else 'LSTM · Open-Meteo'
            info = 'Mốc dự báo '+hour_text(report['cutoff'],'%d/%m/%Y %H:%M')
            if self.page==2:
                info += ' · 72h · Tím = LSTM'
        elif warning:
            info = warning
        else:
            info = 'Dữ liệu · '+hour_text(rows[-1][0],'%d/%m/%Y %H:%M:%S')
        u.lblOrigin.setText(origin)
        report_error = self.report_error if source == 1 else ''
        if report_error:
            info = 'Lỗi lưu dự báo · xem chi tiết khi rê chuột'
        u.lblInfo.setToolTip(report_error)
        u.lblInfo.setText('   '+info)
        u.btnExport.setEnabled(bool(rows) or self.page!=0)
        for i,key in enumerate(self.keys):
            limit = self.limits[i].value()
            self.controls.triggered[i] = bool(rows and rows[-1][1][i]>limit)
            self.limits[i].setVisible(self.page==0)
            self.show_metric(i,key,rows,limit)
        self.controls.refresh()

    def show_metric(self,i,key,rows,limit):
        report = self.report
        future = np.array(report['LSTM']['future'])[:,i]
        decimals = 3 if i==2 else 1
        def value(x):
            return f'{x:.{decimals}f} {UNITS[i]}'
        color = '#117d43'
        detail = 'LSTM (+3h) · '+value(future[2])
        predicted = None
        if self.page==1:
            times = [report['cutoff']+j*3600 for j in range(1,25)]
            data = future
            status = 'LSTM · sau 24 giờ'
        elif self.page==2:
            times = [report['cutoff']+j*3600 for j in range(-71,1)]
            data = np.array(report['history'])[:,i]
            predicted = np.array(report['LSTM']['test'])[:,i]
            mae,rmse,r2 = scores(data,predicted)
            status = 'MAE · 72 giờ'
            detail = f'RMSE {rmse:.3f}' + (f' · R² {r2:.2f}' if r2 is not None else '')
        else:
            times = [r[0] for r in self.rows]
            data = [r[1][i] for r in self.rows]
            alert = self.controls.triggered[i]
            color = '#c6172e' if alert else '#117d43'
            status = ('Vượt ngưỡng' if alert else 'Bình thường') if rows else 'Chờ dữ liệu'
            if not rows or rows[-1][0]!=report['cutoff'] or (self.ui.cboSource.currentIndex() and report['origin']=='sample'):
                detail = 'Giả lập · mỗi giây' if self.ui.cboSource.currentIndex()==2 else 'LSTM · —'
        draw(self.plots[i],i,times,data,predicted)
        number = getattr(self.ui,'lbl'+key)
        number.setText(value(mae if self.page==2 else data[-1]) if times else '—')
        number.setStyleSheet(f'font-size:30px;font-weight:800;color:{color}')
        state = getattr(self.ui,'lblStatus'+key)
        state.setText(status)
        bg = '#ffe3e4' if color=='#c6172e' else '#e3f5ed'
        state.setMaximumHeight(30)
        state.setStyleSheet(f'color:{color};background:{bg};border-radius:10px;padding:3px 8px;font-weight:600')
        getattr(self.ui,'lblForecast'+key).setText(detail)

    def open_data(self):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(FOLDER))):
            QMessageBox.information(self, 'Thư mục dữ liệu', str(FOLDER))

    def export(self):
        import io
        site = self.ui.cboSite.currentIndex()
        export_rows = self.rows.copy()
        name = ['giam_sat','du_bao_24h','kiem_tra_72h'][self.page]
        if not self.page and self.ui.cboSource.currentIndex()==2:
            name = 'gia_lap'
        path,_ = QFileDialog.getSaveFileName(self,'Xuất CSV',str(RESULTS/f'{name}_vitri{site+1}.csv'),'CSV (*.csv)')
        if not path:
            return
        buf = io.StringIO(newline='')
        if self.page:
            export_forecast(buf,self.report,self.page==2)
        else:
            writer = csv.writer(buf)
            writer.writerow(feed.HEADER)
            writer.writerows(feed.row(t,site,v) for t,v in export_rows)
        file = QSaveFile(path)
        raw = buf.getvalue().encode('utf-8-sig')
        if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(raw)!=len(raw) or not file.commit():
            QMessageBox.warning(self,'Lỗi ghi CSV',file.errorString())

