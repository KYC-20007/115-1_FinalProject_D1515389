import csv
import json
import sys
from getpass import getpass  # 輸入課堂密碼時隱藏文字
from pathlib import Path

from paho.mqtt import client as mqtt

from records import count_reminders, make_record, parse_limit, read_recent, save_record

BROKER = "mqtt.clearsky.idv.tw"
PORT = 1883
TOPIC = "D1515389/aita/esp32/curtain/record"  # 與 ESP32 發布的紀錄 Topic 對應
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_DIR / "data" / "curtain_readings.csv"


def record_message(path, payload):
    """讀取一則 JSON 訊息，轉成一筆 CSV 紀錄並回傳。"""
    data = json.loads(payload)
    light = data["light"]
    distance = data["distance_cm"]
    if type(light) is not int or (distance is not None and type(distance) not in (int, float)):
        raise ValueError("感測數值格式錯誤")
    record = make_record(str(light), "" if distance is None else str(distance))
    status = data["status"]
    if not isinstance(status, str) or not status.strip():
        raise ValueError("缺少窗簾狀態")
    record["status"] = status
    save_record(path, record)
    return record


def on_connect(client, userdata, flags, reason_code, properties):
    """連上 MQTT 後開始接收完整量測資料。"""
    if reason_code.is_failure:
        print(f"MQTT 連線失敗：{reason_code}", flush=True)
        client.disconnect()  # 讓使用者核對伺服器設定
        return
    client.subscribe(TOPIC, qos=0)
    print(f"已連上 MQTT，等候感測資料：{TOPIC}", flush=True)


def on_message(client, userdata, message):
    """收到 MQTT 訊息時存檔，錯誤訊息則跳過。"""
    try:
        record = record_message(DATA_FILE, message.payload)
    except (ValueError, TypeError, KeyError, OSError, csv.Error) as error:
        print(f"這筆資料沒有存入：{error}", flush=True)
        return
    distance = record["distance_cm"]
    display = "無回波" if distance is None else f"{distance:.1f} cm"
    print(f'已存檔｜光敏 {record["light"]}｜{display}｜{record["status"]}', flush=True)


def query_records(path, limit):
    """讀取最近幾筆紀錄，印出遞迴統計。"""
    try:
        records = read_recent(path, limit)
    except FileNotFoundError:
        print("目前沒有紀錄。請先啟動自動紀錄，並等 ESP32 傳送資料。")
        return
    except (ValueError, OSError, csv.Error) as error:
        print(f"讀取失敗：{error}")
        return
    for record in records:
        distance = record["distance_cm"]
        display = "無回波" if distance is None else f"{distance:.1f} cm"
        print(f'{record["time"]}｜光敏 {record["light"]}｜{display}｜{record["status"]}')
    print(f"共 {len(records)} 筆，其中 {count_reminders(records)} 筆需要開窗簾。")


def main():
    """預設自動紀錄。可另外指定查詢模式。"""
    args = sys.argv[1:]
    if args == ["--recent"]:
        query_records(DATA_FILE, 10)
        return
    if args == ["--query"]:
        try:
            limit = parse_limit(input("要查最近幾筆（1～100）："))
            query_records(DATA_FILE, limit)
        except (ValueError, EOFError) as error:
            print(f"無法查詢：{error}")
        return
    if args:
        print("請使用 --recent 查最近 10 筆，或使用 --query 自選筆數。")
        return

    user = input("老師的 MQTT 帳號：").strip()  # 輸入先前成功登入的課堂帳號
    password = getpass("老師的 MQTT 密碼：")  # 密碼只在執行時使用
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311)
    client.username_pw_set(user, password)  # 把課堂帳密交給 Broker
    client.on_connect = on_connect  # 登入成功時訂閱 Topic
    client.on_message = on_message  # 收到感測資料時自動存檔
    client.connect_async(BROKER, port=PORT, keepalive=60)
    print(f"正在連線，紀錄檔位置：{DATA_FILE}", flush=True)
    try:
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        client.disconnect()
        print("\n已停止紀錄。")


if __name__ == "__main__":
    main()