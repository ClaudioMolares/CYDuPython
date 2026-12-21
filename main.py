# Teste LVGL + GT911 para Sunton ESP32-8048S070C (firmware lvgl_micropython)
import time
from machine import Pin, I2C

time.sleep(2)  # margem para parar com Ctrl+C se algo correr mal

import lcd_bus
import rgb_display
import lvgl as lv
import task_handler

WIDTH, HEIGHT = 800, 480

# ---------- Display RGB de 16 bits ----------
bus = lcd_bus.RGBBus(
    de=41, vsync=40, hsync=39, pclk=42,
    # B0..B4
    data0=15, data1=7, data2=6, data3=5, data4=4,
    # G0..G5
    data5=9, data6=46, data7=3, data8=8, data9=16, data10=1,
    # R0..R4
    data11=14, data12=21, data13=47, data14=48, data15=45,
    freq=12_000_000,
    hsync_front_porch=20, hsync_pulse_width=30, hsync_back_porch=16,
    hsync_idle_low=True,
    vsync_front_porch=22, vsync_pulse_width=13, vsync_back_porch=10,
    vsync_idle_low=True,
    pclk_active_low=True,
)

# Dois buffers parciais (1/10 do ecrã) na PSRAM
BUF_SIZE = WIDTH * HEIGHT * 2 // 10
buf1 = bus.allocate_framebuffer(BUF_SIZE, lcd_bus.MEMORY_SPIRAM)
buf2 = bus.allocate_framebuffer(BUF_SIZE, lcd_bus.MEMORY_SPIRAM)

display = rgb_display.RGBDisplay(
    data_bus=bus,
    display_width=WIDTH,
    display_height=HEIGHT,
    frame_buffer1=buf1,
    frame_buffer2=buf2,
    backlight_pin=2,
    color_space=lv.COLOR_FORMAT.RGB565,
)
display.init()
display.set_backlight(100)

# ---------- Touch GT911 ----------
# O pino INT não está ligado, por isso o reset é feito aqui à mão.
rst = Pin(38, Pin.OUT, value=0)
time.sleep_ms(20)
rst.value(1)
time.sleep_ms(100)

i2c_bus = I2C(1, scl=Pin(20), sda=Pin(19), freq=400_000)
found = i2c_bus.scan()
print("I2C:", [hex(a) for a in found])
ADDR = 0x5D if 0x5D in found else 0x14


def reg_read(reg, n):
    return i2c_bus.readfrom_mem(ADDR, reg, n, addrsize=16)


def reg_write(reg, value):
    i2c_bus.writeto_mem(ADDR, reg, bytes([value]), addrsize=16)


print("Produto:", reg_read(0x8140, 4))
r = reg_read(0x8146, 4)
print("Resolucao:", r[0] | r[1] << 8, "x", r[2] | r[3] << 8)
reg_write(0x8040, 0)  # modo normal: enviar coordenadas

last_x, last_y, pressed = 0, 0, False


def touch_read(indev, data):
    global last_x, last_y, pressed
    try:
        status = reg_read(0x814E, 1)[0]
        if status & 0x80:  # ha dados novos
            if status & 0x0F:
                p = reg_read(0x8150, 4)
                last_x = p[0] | p[1] << 8
                last_y = p[2] | p[3] << 8
                if not pressed:
                    print("Toque:", last_x, last_y)
                pressed = True
            else:
                pressed = False
            reg_write(0x814E, 0)
    except OSError as e:
        print("Erro I2C:", e)
        pressed = False
    data.point.x = last_x
    data.point.y = last_y
    data.state = lv.INDEV_STATE.PRESSED if pressed else lv.INDEV_STATE.RELEASED


indev = lv.indev_create()
indev.set_type(lv.INDEV_TYPE.POINTER)
indev.set_read_cb(touch_read)
indev.set_display(lv.display_get_default())

# ---------- Interface de teste ----------
scr = lv.screen_active()
scr.set_style_bg_color(lv.color_hex(0x0F172A), 0)


def square(color, align):
    o = lv.obj(scr)
    o.set_size(80, 80)
    o.set_style_bg_color(lv.color_hex(color), 0)
    o.align(align, 0, 0)


# Verificação de cores e orientação
square(0xFF0000, lv.ALIGN.TOP_LEFT)      # vermelho
square(0x00FF00, lv.ALIGN.TOP_RIGHT)     # verde
square(0x0000FF, lv.ALIGN.BOTTOM_LEFT)   # azul

label = lv.label(scr)
label.set_text("Toque no botao")
label.set_style_text_color(lv.color_hex(0xFFFFFF), 0)
label.align(lv.ALIGN.CENTER, 0, -80)

count = 0


def clicked(event):
    global count
    count += 1
    label.set_text("Cliques: %d" % count)


btn = lv.button(scr)
btn.set_size(220, 80)
btn.center()
btn.add_event_cb(clicked, lv.EVENT.CLICKED, None)
btn_label = lv.label(btn)
btn_label.set_text("OK")
btn_label.center()

th = task_handler.TaskHandler()
