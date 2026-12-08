---
title: "Espressif ESP32-S31徹底解剖：デュアルコアRISC-V＋Wi-Fi 6／802.15.4とWeAct 44GPIOボード、USB-C二系統電源設計"
date: 2026-12-09
tags:
- ESP32-S31
- RISC-V
- Wi-Fi-6
- USB-C
- Matter
readingTime: "12 min"
description: "Espressifの新フラグシップESP32-S31（デュアルコアRISC-V 320MHz、Wi-Fi 6、BLE 5.4、802.15.4）をデータシートから解剖し、WeActの44GPIO Core BoardとUSB-C二系統の電源・ESD設計、TWTを活かす電池駆動IoTの作例を紹介します。"
---

## 最新技術ニュース・新製品ディープダイブ

### ESP32-S31：ESP32ファミリの新フラグシップ

Espressif の **ESP32-S31** は、2026年3月に発表され同年7月に量産へ移行した ESP32 ファミリの新フラグシップです（データシートは現時点で Pre-release v0.5）。高性能（HP）システムに **32-bit RISC-V デュアルコア（最大 320 MHz、5段パイプライン、RV32IMAFC、コア毎に単精度 FPU、片方のコアに SIMD）**、低電力（LP）システムに **32-bit RISC-V シングルコア（最大 40 MHz、2段パイプライン）** を載せ、無線は **2.4 GHz Wi-Fi 6（802.11ax）、Bluetooth 5.4（LE）＋Bluetooth Classic、IEEE 802.15.4（Zigbee 3.0 / Thread 1.4 / Matter）** を 1 チップに統合しています。メモリは **512 KB HP SRAM＋32 KB LP SRAM、320 KB ROM** で、**16 MB / 32 MB の Octal SPI PSRAM をインパッケージ**（ESP32-S31NRV16 / NRV32）し、フラッシュと PSRAM への同時アクセスに対応します。パッケージは **QFN80（8×8 mm）**、GPIO は最大 **60 本**です。

Wi-Fi 6 は 2.4 GHz 帯のみで、20 MHz-only（非 AP モード）ながら **上下リンク OFDMA、下り MU-MIMO、ビームフォーミー、Spatial Reuse、TWT（Target Wake Time）** を備え、802.11b/g/n 互換で最大 150 Mbps です。Bluetooth は Mesh 1.1、LE Audio、AoA/AoD による方向探知、PAwR（Periodic Advertising with Responses）に対応し、Classic の BR/EDR（1 / 2 / 3 Mbps）も復活しました。さらに **USB 2.0 High-Speed OTG＋USB-Serial/JTAG、Gigabit Ethernet MAC、8〜16-bit DVP カメラ、RGB ディスプレイ、PPA（Pixel Processing Accelerator）、JPEG コーデック** と、従来はアプリケーションプロセッサ級だった周辺機能を内蔵します。デュアルコア 320 MHz 時の CoreMark は **2195.20（6.86 CoreMark/MHz）** とデータシートに記載されています。

### WeAct ESP32-S31 Core Board：44本の GPIO を 2.54 mm ピッチで引き出す

この S31 を載せた開発ボードとして、WeAct の **ESP32-S31 Core Board**（2026年12月7日、CNX Software）が登場しました。モジュールは **ESP32-S31-WROOM-3-N16R16V（16 MB フラッシュ＋16 MB PSRAM）** で、基板サイズ **55.7×40 mm** に **44 本の GPIO を 2.54 mm ピッチのヘッダで引き出し** ています。microSD スロット、**USB-C を 2 系統（USB 2.0 HS OTG 用と、書込み・デバッグ用の USB-Serial/JTAG FS 用）**、Boot（IO61）・Reset（EN）・Key（IO43）ボタン、IO42 の WS2812 RGB LED を備え、価格は AliExpress で **11.25 ドル** です。回路図 PDF、23ページのデータシート、STEP ファイル、RGB LED・microSD・UART の ESP-IDF サンプルが GitHub で公開されています。

| 比較項目 | ESP32-S31 | ESP32-S3 |
| --- | --- | --- |
| CPU | RISC-V デュアルコア（最大 320 MHz）＋LP コア | Xtensa LX7 デュアルコア（最大 240 MHz） |
| Wi-Fi | 2.4 GHz Wi-Fi 6（OFDMA / TWT） | 2.4 GHz Wi-Fi 4 |
| Bluetooth | BLE 5.4＋Classic、Mesh 1.1、LE Audio | BLE 5.0 LE |
| 802.15.4 | あり（Zigbee 3.0 / Thread 1.4 / Matter） | なし |
| 内蔵 SRAM | 512 KB | 512 KB |
| PSRAM | 16 / 32 MB インパッケージ（Octal SPI） | 外付け（Octal SPI） |
| GPIO | 最大 60 本 | 最大 45 本 |
| 有線 / 周辺 | GbE MAC、USB HS OTG、DVP、JPEG | USB OTG、LCD / カメラ |

S31 の位置づけは「S3 の後継の無線 MCU」ではなく、「無線＋有線＋マルチメディアを 1 チップでこなすゲートウェイ級 MCU」です。ただしデータシートは Pre-release v0.5 で、ESP-IDF の対応状況も流動的なため、採用時は最新の公式ドキュメントで確定仕様を確認してください。

### KiCad 基板設計で押さえるべき 3 つの要点

1. **Octal SPI PSRAM の配線**: 250 MHz 8-bit DDR の PSRAM は、8 本のデータ線＋クロックを等長・短距離でまとめ、フラッシュと PSRAM の同時アクセスを活かすために電源デカップリングをチップ直近に配置します。
2. **2.4 GHz アンテナと 60 本 GPIO の共存**: WROOM-3 は PCB アンテナ内蔵のため、アンテナ直下の全層銅箔抜き（Keep-out）と、高速 GPIO 配線のアンテナ領域への侵入禁止を守ります。
3. **QFN80（0.4 mm ピッチ）の実装**: 8×8 mm・80 ピンのファインピッチ QFN は、はんだペーストの開口率とリフロー温度プロファイルに注意し、GND パッド直下のサーマルビアははんだ吸い上げ防止のため小径・ソルダーマスクで塞ぐ設計にします。

---

## 回路設計・実装の実践ノウハウ

### USB-C 二系統の電源・ESD設計

WeAct ボードのように **USB-C を 2 系統**（HS OTG 用と USB-Serial/JTAG FS 用）載せる設計では、電源経路の整理が最初の関門です。USB-C シンクとして各ポートの CC1 / CC2 には **Rd 5.1 kΩ（±10%）** のプルダウンを付け、相手に 5 V 給電を要求します。2 つの VBUS とヘッダからの 5 V が互いに逆流しないよう、**ショットキーダイオードによる OR 接続（順方向降下 約 0.3 V）か、ロードスイッチ／理想ダイオードによる切替え** を入れます。ダイオード OR の場合、後段の 3.3 V 安定化は入力電圧が $5.0 - 0.3 = 4.7\,\text{V}$ になる前提で設計します。

5 V から 3.3 V への変換は、Wi-Fi 送信時のピーク電流を見込んで選びます。LDO を使う場合の損失は

$$
P_{\text{loss}} = (V_{\text{in}} - V_{\text{out}}) \times I = (5.0 - 3.3) \times I
$$

で、仮に $I = 300\,\text{mA}$ とすると $P_{\text{loss}} \approx 0.51\,\text{W}$ となり、SOT-223 クラスの小型 LDO では放熱設計が必要です。ピーク電流が大きい・連続送信が多い用途では **降圧 DC-DC（バックコンバータ）** を選び、スイッチングノイズが RF に回らないようインダクタ電流ループを最小化し、RF 電源ピン直近に低 ESL コンデンサを置きます。VBUS のバルク容量は USB 2.0 の突入電流制限に配慮し、必要最小限＋ソフトスタートで調整します。

信号側では、HS（480 Mbps）の D+/D- は **差動 90 Ω ±15%** で配線し、コネクタ直近に **容量の小さい USB 専用 ESD アレイ** を配置します。TVS の対地容量が大きいと HS のアイパターンが劣化するため、ESD 素子は D+/D- の分岐を最短にし、GND リターンをコネクタのシェル GND へ直結します。FS ポート側も同じ TVS を共用せず、ポート毎に独立配置するのが基本です。

---

## 特定領域の深掘り＆プロジェクトアイデア

### TWT と LP コアを活かす電池駆動 IoT

Wi-Fi 6 の **TWT** は、アクセスポイントと端末が起床タイミングを事前に交渉し、端末が決められた時刻まで深いスリープに入れる仕組みです。従来の Wi-Fi がビーコン周期ごとに目覚めていたのに対し、TWT では **スリープ時間を秒〜分単位で延ばせる** ため、電池駆動センサの消費電力を大幅に下げられます。さらに OFDMA により混雑環境でも小さなリソースユニットで効率よく送受信できます。S31 では **LP コア（40 MHz）がセンサのポーリングや閾値監視を担い、HP デュアルコアは必要なときだけ起きる** という役割分担が可能で、TWT と組み合わせることで「常時接続なのに電池が持つ」設計が現実味を帯びます。

### 応用アイデア：Matter ボーダールータ＋環境センサハブ

S31 1 チップで **Thread ボーダールータ（802.15.4）＋Wi-Fi 6 アップリンク** を構成し、44 本の GPIO に温湿度・CO₂・人感センサを直結、microSD にログを残す環境センサハブを作ります。従来は ESP32-C6＋ホスト MCU や 2 チップ構成が必要だった Matter ゲートウェイを、WeAct ボード 1 枚（11.25 ドル）で試作できるのがポイントです。LP コアでセンサを 1 分ごとに巡回し、TWT で Wi-Fi 送信を集約すれば、単三電池 2 本での長期動作も検討できます。まずは ESP-IDF の Thread / Matter サンプルでボーダールータとして起動し、スマホの Matter コントローラからセンサが見えることを確認するのが第一歩です。

---

## 参考文献・使用ソース

- [WeAct ESP32-S31 Core Board – A Compact WiFi 6, BLE 5.4, and Zigbee/Thread board with 44 GPIO pins — CNX Software](https://www.cnx-software.com/2026/12/07/weact-esp32-s31-core-board-a-compact-wifi-6-ble-5-4-and-zigbee-thread-board-with-44-gpio-pins/)
- [ESP32-S31-WROOM-1 Datasheet v0.1 (ESP32-S31-WROOM-3 同シリーズ) — Espressif](https://espressif.com/documentation/esp32-s31-wroom-1_datasheet_en.pdf)
- [ESP32-S31 Series Datasheet v0.5 — Espressif (via Mouser hosted PDF: ESP32-S31-WROOM)](https://co.mouser.com/catalog/specsheets/Espressif%20_07-27-2026_ESP32-S31-WROOM.pdf)
- [ESP32-S31 Explained: Specs, RISC-V, Wi-Fi 6 and ESP32-S3 Comparison — TeachMeMicro](https://www.teachmemicro.com/esp32-s31-explained-specs-risc-v-wi-fi-6-and-esp32-s3-comparison/)
