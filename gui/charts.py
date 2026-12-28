import pyqtgraph as pg
from sources.open_meteo import hour_text
from config import UNITS

COLORS = ['#ee7209', '#1178df', '#098950']


def prepare(plot, i):
    plot.setBackground('#fbfdff')
    plot.hideButtons()
    plot.setMenuEnabled(False)
    plot.setMouseEnabled(x=False, y=False)
    plot.showGrid(y=True, alpha=0.17)
    plot.getAxis('left').setWidth(57)
    for side in ['left', 'bottom']:
        axis = plot.getAxis(side)
        axis.setTextPen('#173b5c')
        axis.setPen('#c2d3e3')
    plot.setTitle(UNITS[i], color='#173b5c', size='10pt')


def draw(plot, i, times, values, predicted=None):
    plot.clear()
    if not times:
        return
    ticks = [(times[round(k*(len(times)-1)/6)], None) for k in range(7)]
    fmt = '%d/%m %Hh' if len(times)>25 else '%H:%M'
    if times[-1]-times[0]<3600:
        fmt = '%H:%M:%S'
        ticks = ticks[::2]
    elif len(times)>25:
        ticks = ticks[::2]
    plot.getAxis('bottom').setTicks([[(x, hour_text(x, fmt)) for x,_ in ticks]])
    color = COLORS[i]
    low = min(values)
    bottom = low - max(0.01, (max(values)-low)*0.18)
    plot.plot(times, values, pen=pg.mkPen(color, width=2.6),
              symbol='o' if len(times)<=25 else None, symbolSize=7,
              symbolPen=pg.mkPen(color,width=2), symbolBrush='white',
              fillLevel=bottom, brush=pg.mkBrush(color+'20'))
    if predicted is not None:
        plot.plot(times, predicted, pen=pg.mkPen('#952aa7', width=2))
    plot.autoRange(padding=0.045)

