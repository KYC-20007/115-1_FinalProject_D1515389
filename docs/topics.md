# MQTT Topic 規劃

- Broker：`mqtt.clearsky.idv.tw:1883`
- Topic 前綴：`D1515389/aita/esp32/curtain/`。
- 各 Topic 使用 QoS 0、Retain 否。感測值會持續更新，少一筆時可等下一筆。新訂閱者從接下來的讀值開始顯示。

| 後綴 | 方向（透過 Broker） | Payload 範例 | 用途 |
|---|---|---|---|
| `light` | ESP32 發布、Node-RED 訂閱 | `2251` | 顯示光敏數值 |
| `distance` | ESP32 發布、Node-RED 訂閱 | `15.3` | 顯示距離（cm）。無有效回波時不更新 |
| `status` | ESP32 發布、Node-RED 與 ESP32 訂閱 | `窗簾已拉開` | 顯示狀態。ESP32 收到第一筆會在 Thonny 印出 |
| `record` | ESP32 發布、電腦端 Python 訂閱 | `{"light":2251,"distance_cm":15.3,"status":"窗簾已拉開"}` | 自動寫入 CSV。無有效回波時距離為 `null` |

ESP32 連線失敗或斷線時，本機量測、燈號與蜂鳴器會繼續。網路恢復後重跑板子程式，繼續傳送新值。
