import csv  # 載入 CSV 讀寫工具
import math  # 用來檢查距離是不是有限的數字
from collections import deque  # 讀取舊資料時，只保留需要的最後幾筆
from datetime import datetime  # 讀取電腦的日期和時間

FIELDS = ("time", "light", "distance_cm", "status")  # 設定 CSV 欄位順序
LIGHT_LIMIT = 2400  # 讀值小於 2400 代表窗邊夠亮
DISTANCE_LIMIT = 15  # 小於等於 15 公分代表窗簾關著
REMINDER = "請拉開窗簾"  # 提醒狀態的文字，存檔和統計都使用它


def classify_reading(light, distance):  # 根據光線和距離判斷提醒狀態
    """回傳此筆讀值對應的中文狀態。"""  # 說明函式會回傳的資料
    if light >= LIGHT_LIMIT:  # 光線讀值達門檻代表窗邊太暗
        return "窗邊太暗"  # 用狀態文字表示光線不足
    if distance is None:  # 窗邊夠亮，但超音波沒有有效回波
        return "無回波，無法判斷窗簾"  # 提醒這次無法判定
    if distance <= DISTANCE_LIMIT:  # 障礙物離感測器近，代表窗簾關著
        return REMINDER  # 提醒使用者拉開窗簾
    return "窗簾已拉開"  # 夠亮而且距離超過門檻


def make_record(light_text, distance_text):  # 檢查並整理使用者輸入的讀值
    """回傳一筆感測紀錄字典，輸入無效時拋出 ValueError。"""  # 說明驗證結果
    try:  # 檢查光敏讀值是否能轉成整數
        light = int(light_text)  # 將文字轉成光敏讀值
    except ValueError:  # 光敏讀值不是整數時
        raise ValueError("光敏數值請輸入 0～4095 的整數。") from None  # 提供可讀的錯誤訊息
    if not 0 <= light <= 4095:  # 檢查光敏數值是否在範圍內
        raise ValueError("光敏數值請輸入 0～4095 的整數。")  # 拒絕超出範圍的值

    try:  # 檢查距離欄位是否能轉成數字
        distance = float(distance_text) if distance_text.strip() else None  # 距離留空代表無回波
    except ValueError:  # 距離不是數字時
        raise ValueError("距離請輸入正數，無回波就留空。") from None  # 提示輸入格式
    if distance is not None and (not math.isfinite(distance) or distance <= 0):  # 排除非有限值、零與負值
        raise ValueError("距離請輸入正數，無回波就留空。")  # 回報距離輸入錯誤

    return {  # 用字典保存一筆紀錄
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),  # 記下輸入資料的時間
        "light": light,  # 記下光敏數值
        "distance_cm": distance,  # 記下距離，沒有回波時用 None
        "status": classify_reading(light, distance),  # 用同一筆數值判斷狀態
    }  # 完成紀錄字典


def parse_limit(text):  # 檢查想查詢的筆數
    """回傳 1～100 的整數，格式錯誤時拋出 ValueError。"""  # 說明查詢限制
    try:  # 檢查文字能不能轉成整數
        limit = int(text)  # 將查詢筆數轉成整數
    except ValueError:  # 無法轉成整數時
        raise ValueError("查詢筆數請輸入 1～100 的整數。") from None  # 顯示錯誤提示
    if not 1 <= limit <= 100:  # 限制查詢與遞迴處理的資料量
        raise ValueError("查詢筆數請輸入 1～100 的整數。")  # 提示可輸入範圍
    return limit  # 回傳通過驗證的查詢筆數


def save_record(path, record):  # 把一筆資料寫到指定的 CSV 路徑
    """附加一筆紀錄，新檔案先寫入欄名。"""  # 說明檔案寫入方式
    path.parent.mkdir(parents=True, exist_ok=True)  # 必要時建立資料目錄
    needs_header = not path.exists() or path.stat().st_size == 0  # 檔案不存在或是空檔才需要欄名
    with open(path, "a", encoding="utf-8-sig", newline="") as file:  # 開啟 CSV 並在末尾附加資料
        writer = csv.DictWriter(file, fieldnames=FIELDS)  # 建立按照欄位順序寫入的工具
        if needs_header:  # 如果這是新檔案或空檔
            writer.writeheader()  # 先寫入欄名
        writer.writerow(record)  # 寫入一筆讀值，None 會存成空欄


def read_recent(path, limit):  # 讀取最近幾筆 CSV 資料
    """回傳近期紀錄的 list，略過格式不正確的列。"""  # 說明回傳資料和壞資料的處理
    recent = deque(maxlen=limit)  # 只保留指定筆數的有效紀錄
    with open(path, encoding="utf-8-sig", newline="") as file:  # 以文字方式開啟 CSV
        reader = csv.DictReader(file)  # 讓每一列讀成一個字典
        if tuple(reader.fieldnames or ()) != FIELDS:  # 檢查是否為本程式建立的 CSV 格式
            raise ValueError("CSV 欄位不符合專題格式。")  # 將錯誤交由主程式顯示
        for row in reader:  # 用迴圈逐列處理歷史資料
            try:  # 檢查這一列的讀值是否能使用
                record = make_record(row["light"], row["distance_cm"])  # 重新驗證數值並計算狀態
                datetime.fromisoformat(row["time"])  # 驗證原本的時間文字
                record["time"] = row["time"]  # 保留存檔時的時間
                if row["status"]:
                    record["status"] = row["status"]  # 保留 ESP32 傳來的狀態
                recent.append(record)  # 把這筆有效資料放進近期紀錄
            except (ValueError, TypeError, AttributeError):  # 遇到格式錯誤或缺欄時
                print("略過一筆格式不正確的 CSV 資料。")  # 顯示提示後繼續讀下一列
    return list(recent)  # 把最近的紀錄以 list 交給主程式


def count_reminders(records, index=0):  # 從第 index 筆開始用遞迴計數
    """回傳剩餘紀錄中「請拉開窗簾」的筆數。"""  # 說明統計內容
    if index >= len(records):  # 索引超過最後一筆時，遞迴停止
        return 0  # 沒有剩餘資料就回傳零
    current_count = 1 if records[index]["status"] == REMINDER else 0  # 這一筆有提醒就加一
    return current_count + count_reminders(records, index + 1)  # 把這筆和後面所有紀錄的結果加起來
