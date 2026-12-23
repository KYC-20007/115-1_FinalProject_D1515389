import json
import network
from machine import ADC, PWM, Pin, time_pulse_us
from time import sleep_ms, sleep_us
from umqtt.simple import MQTTClient, MQTTException

# ===== 填寫連線設定 =====
WIFI_NAME = "Shadow1"
WIFI_PASSWORD = "52207920"
MQTT_USER = "aita"
MQTT_PASSWORD = "AITAb109"

BROKER = "mqtt.clearsky.idv.tw"
PORT = 1883
CLIENT_ID = b"D1515389"

# 每條 Topic 都以自己的學號開頭
TOPIC = b"D1515389/aita/esp32/curtain/"
STATUS_TOPIC = TOPIC + b"status"

LIGHT_LIMIT = 2400      # 光敏數值小於 2400，代表窗邊夠亮
DISTANCE_LIMIT = 15     # 距離小於等於 15 公分，判定窗簾關著

# ===== ESP32 接線 =====
light_sensor = ADC(Pin(34))           # 讀取光敏電阻
light_sensor.atten(ADC.ATTN_11DB)     # 設定類比量測範圍
trig = Pin(5, Pin.OUT, value=0)       # 超音波 TRIG
echo = Pin(18, Pin.IN)                 # 超音波 ECHO 經降壓後接入
red = Pin(23, Pin.OUT, value=0)       # 紅燈
green = Pin(22, Pin.OUT, value=0)     # 綠燈
buzzer_pin = Pin(25, Pin.IN)          # 蜂鳴器控制腳

received_status = False


def read_distance(trigger, receiver):
    """量測一次距離，沒有有效回波就回傳 None。"""
    trigger.value(1)
    sleep_us(10)  # 發出 10 微秒的觸發脈衝
    trigger.value(0)

    try:
        duration = time_pulse_us(receiver, 1, 30000)
    except OSError:
        return None

    if duration <= 0:
        return None

    return duration * 0.0343 / 2  # 回波走了來回兩趟，所以除以 2


def decide_state(light, distance):
    """回傳狀態代號、提醒文字和蜂鳴器聲數。"""
    if light >= LIGHT_LIMIT:
        return "dark", "窗邊太暗", 0

    if distance is None:
        return "unknown", "無回波，無法判斷窗簾", 0

    if distance <= DISTANCE_LIMIT:
        return "closed", "請拉開窗簾", 3

    return "open", "窗簾已拉開", 2


def beep(times):
    """讓蜂鳴器響指定次數，每聲之間稍微停一下。"""
    for index in range(times):
        buzzer = PWM(buzzer_pin, freq=2000, duty=100)
        try:
            sleep_ms(150)
        finally:
            buzzer.deinit()           # 每一聲結束後停止 PWM
            buzzer_pin.init(Pin.IN)

        if index < times - 1:
            sleep_ms(150)


def receive_status(topic, message):
    """印出第一筆從 Broker 收回的狀態，確認訂閱有收到資料。"""
    global received_status

    if topic == STATUS_TOPIC and not received_status:
        print("MQTT 訂閱收到狀態：", message.decode())
        received_status = True       # 只印第一筆，避免訊息一直刷屏


def close_mqtt(client):
    """關閉 MQTT 連線。"""
    if client is not None and client.sock is not None:
        try:
            client.sock.close()
        except OSError:
            pass


def connect_mqtt():
    """先連上 Wi-Fi，再登入老師的 MQTT Broker。"""
    client = None
    step = "Wi-Fi 連線"

    try:
        wifi = network.WLAN(network.STA_IF)
        wifi.active(True)

        if not wifi.isconnected():
            wifi.connect(WIFI_NAME, WIFI_PASSWORD)
            for _ in range(20):
                if wifi.isconnected():
                    break
                sleep_ms(1000)

        if not wifi.isconnected():
            raise OSError("請確認手機熱點設定")

        print("Wi-Fi 已連上：", wifi.ifconfig()[0])
        step = "MQTT 登入"

        client = MQTTClient(
            CLIENT_ID,
            BROKER,
            port=PORT,
            user=MQTT_USER.encode(),
            password=MQTT_PASSWORD.encode(),
            keepalive=60,
        )
        client.set_callback(receive_status)
        client.connect()
        print("MQTT 登入成功")

        step = "訂閱窗簾狀態"
        try:
            client.subscribe(STATUS_TOPIC, qos=0)
        except MQTTException as error:
            print("狀態訂閱失敗，繼續嘗試發布資料：", error)
            return client, False

        print("已訂閱：", STATUS_TOPIC.decode())
        return client, True

    except (OSError, MQTTException) as error:
        print(step + "失敗：", error)
        close_mqtt(client)
        return None, False


def publish_reading(client, light, distance, status):
    """將數值送到 Dashboard，並傳一筆完整資料給電腦存檔。"""
    client.publish(TOPIC + b"light", str(light).encode(), qos=0)

    if distance is not None:
        client.publish(
            TOPIC + b"distance",
            f"{distance:.1f}".encode(),
            qos=0,
        )

    client.publish(STATUS_TOPIC, status.encode(), qos=0)

    # 這筆完整資料由電腦端接收後寫入 CSV
    record = {
        "light": light,
        "distance_cm": distance,
        "status": status,
    }
    client.publish(TOPIC + b"record", json.dumps(record).encode(), qos=0)


def main():
    """持續量測、控制燈號與蜂鳴器，並傳送資料。"""
    client, subscribed = connect_mqtt()
    previous_state = None
    was_bright = False

    try:
        while True:
            light = light_sensor.read()
            distance = read_distance(trig, echo)
            state, status, times = decide_state(light, distance)

            red.value(state == "closed")
            green.value(state == "open")

            if state == "dark" and was_bright:
                beep(1)  # 剛從亮變暗時響一聲
            elif times > 0 and state != previous_state:
                beep(times)  # 剛進入新狀態時才響

            if state != "unknown":
                previous_state = state
            was_bright = light < LIGHT_LIMIT

            if client is not None:
                try:
                    if subscribed:
                        client.check_msg()  # 檢查是否收到 Broker 轉發的狀態
                    publish_reading(client, light, distance, status)
                except OSError as error:
                    print("MQTT 中斷，繼續本機量測與提醒：", error)
                    close_mqtt(client)
                    client = None

            distance_text = "無回波" if distance is None else f"{distance:.1f} cm"
            print(f"光敏數值：{light}｜距離：{distance_text}｜{status}")
            sleep_ms(1000)
    finally:
        close_mqtt(client)


if __name__ == "__main__":
    main()