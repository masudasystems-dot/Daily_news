---
title: "ESP32-P4徹底解剖：無線レス400MHz RISC-Vの電源・PCB設計要点と、降圧DC-DCホットループ最適化・I2S/TDMクロック設計"
date: 2026-12-04
tags:
  - ESP32-P4
  - RISC-V
  - 電源設計
  - PCBレイアウト
  - I2S-TDM
readingTime: "12 min"
description: "Espressifの無線非搭載ハイエンドMCU「ESP32-P4」のHP/LPデュアル電源ドメインと内蔵LDO構成を掘り下げ、KiCadでの4層基板設計・同期整流降圧DC-DCの定数選定・I2S/TDMのAPLLクロック設計とDMA実装まで一気通貫で解説します。"
---

## 【メイン】最新技術ニュース・新製品ディープダイブ

### 無線を切り離した異端の高性能MCU「ESP32-P4」の狙いとアーキテクチャ

Espressif Systems の **ESP32-P4** は、従来の ESP32 シリーズの常識を覆す「Wi-Fi / Bluetooth 無線ペリフェラルを一切搭載しない」高性能アプリケーションプロセッサ寄りのマイコンです。40 nm プロセスで製造され、無線フロントエンドのダイ面積・ノイズ源・消費電力制約から解放されたことで、エッジ AI・HMI・マルチメディア処理に特化したバス構造とペリフェラル構成を獲得しています。

コア構成は明確なヘテロジニアス設計です。**High-Performance (HP) システム**には 5 段パイプラインを持つ 32-bit RISC-V デュアルコアを搭載し、チップリビジョン v3.x では最大 **400 MHz**（初期リビジョン v1.x 系では最大 360 MHz）で動作します。ISA は `RV32IMAFC` に加えてコードサイズ圧縮拡張（`Zcb`, `Zcmp`, `Zcmt`）、さらに Espressif 独自の AI/DSP 向け SIMD 拡張命令（`Xai`）およびハードウェアループ命令（`Xhwlp`）を統合しています。一方、常時監視やスリープ時のハウスキーピングを担う **Low-Power (LP) システム**には最大 **40 MHz** 動作のシングルコア RISC-V を独立配置し、HP 側の電源を遮断した状態でもタッチ入力や低速センサー監視、タイマー起床を継続できます。

メモリ階層も従来の無線系 ESP32 から大きく引き上げられました。HP 側に **768 KB のオンチップ L2MEM（SRAM）** を備えるほか、SIP（System-in-Package）バリアントでは最大 **32 MB の高速 PSRAM** をパッケージ内に統合でき、MIPI-CSI / MIPI-DSI、ハードウェア H.264 エンコーダ、JPEG コーデック、2D-DMA / AXI-DMA といった高帯域ペリフェラルが CPU を介さず直接フレームバッファへアクセスできる設計になっています。また、ESP32-S3 では Full-Speed（12 Mbps）止まりだった USB OTG が、ESP32-P4 では **USB 2.0 High-Speed（480 Mbps）** に対応した点も、高速データロガーや UVC カメラ・多チャンネル USB Audio デバイスを設計する上で決定的な差別化ポイントです。

### 従来MCU（ESP32-S3 / STM32H7）との実務比較

実際のプロジェクトで「ESP32-S3 で粘るべきか、ESP32-P4 に上げるべきか、それとも STM32H7 系を選ぶべきか」を判断するため、ハードウェア設計観点で主要仕様を比較します。

| 比較項目 | ESP32-P4 | ESP32-S3 | STM32H743 / H750 系 |
| --- | --- | --- | --- |
| メインコア / 最大クロック | Dual RISC-V (RV32IMAFC + Xai) / 最大 400 MHz | Dual Xtensa LX7 / 240 MHz | Cortex-M7 / 最大 480 MHz |
| 低消費電力サブコア | Single RISC-V / 最大 40 MHz | ULP-RISC-V / FSM | なし（H745/H747 は M4 併載） |
| オンチップ SRAM | 768 KB HP L2MEM + LP SRAM | 512 KB SRAM | 最大 1 MB SRAM（TCM 含む） |
| 外部/SIP PSRAM | 最大 32 MB SIP PSRAM（高帯域） | Octal SPI PSRAM（最大 8〜16 MB 運用が多い） | FMC / OSPI 経由で外付け |
| 映像・UIペリフェラル | MIPI-CSI / MIPI-DSI, H.264, JPEG, ISP | LCD RGB/8080, DVP カメラ | LTDC, DCMI, JPEG（一部） |
| USB インターフェース | **USB 2.0 High-Speed OTG (480 Mbps)** | USB 1.1 Full-Speed OTG (12 Mbps) | USB HS（外部 ULPI PHY 必須が多い） |
| 無線機能 | なし（ESP32-C6 等を SDIO/SPI 接続） | Wi-Fi 4 + BLE 5 | なし（外部モジュール接続） |
| 推奨最小基板層数 | **4 層以上**（高速信号＋電源分離） | 2 層でも可（RF 整合に注意） | 4 層以上 |

ESP32-P4 の最大の旨味は、**Linux SBC（Raspberry Pi Zero や Allwinner 系）を組むほど OS 起動時間や電源シーケンス・DDR 配線に苦しみたくはないが、Cortex-M4/ESP32-S3 では映像・音声・高解像度 UI の帯域が足りない** という中間領域を、ESP-IDF（FreeRTOS）のまま埋められる点にあります。無線が必要な場合は、Espressif 公式の `esp-hosted` 構成で **ESP32-C6** や **ESP32-C5** を SDIO 2.0（または SPI）経由のコンパニオンチップとして接続する設計が標準解になります。これにより、2.4 GHz / 5 GHz の RF 回路を認証済みモジュール側に完全に閉じ込め、メイン基板のデジタル高速部・アナログ音声部と物理分離できるメリットも生まれます。

### KiCad で組む際の電源ドメイン・内蔵LDO・基板設計ポイント

ESP32-P4 を自前基板に載せる際、ESP32-S3 感覚の 2 層基板・単一 3.3 V レール設計を持ち込むと高確率で起動不安定や EMI 問題に直面します。Espressif の公式データシートおよび Hardware Design Guidelines に基づき、特に見落としやすい設計ポイントを整理します。

#### 1. HP / LP 電源ドメインと 4ch 内蔵プログラマブル LDO の理解
ESP32-P4 は内部に **4 チャンネルのプログラマブル LDO** を統合しており、コア電圧やパッケージ内 Flash / PSRAM、MIPI PHY 等の電源供給に利用されます。外部からは主に 3.3 V 系レールを供給しつつ、内蔵 LDO の出力安定化用外付けコンデンサ（低 ESR の MLCC）を該当ピンの直近に配置する必要があります。特に以下の点に注意してください。

- **Flash 電源電圧（`VDDO_FLASH`）と eFuse の罠**: SIP または外付け Flash 向けの電源は、eFuse 設定によりデフォルト 3.3 V と 1.8 V を切り替えられます。1.8 V 専用の高密度 NOR Flash を載せた基板で初回書き込み前に 3.3 V が印加されないよう、ハードウェアのブートストラップ設定と eFuse 書き込み手順を必ず事前に固定しておく必要があります。
- **電源供給電流の余裕**: 400 MHz デュアルコア稼働＋H.264 エンコード＋MIPI 駆動＋SIP PSRAM アクセスが重なる瞬間ピーク電流は数百 mA〜1 A 級に達します。さらに SDIO 接続の ESP32-C6 コンパニオンを同一 3.3 V レールにぶら下げる場合、Wi-Fi TX バースト（瞬間 400〜500 mA）と重畳するため、メインの 3.3 V 降圧 DC-DC には最低でも **2 A〜3 A 出力クラス**を選定し、ESP32-P4 のデジタル電源ピン群と無線モジュール側でフェライトビーズまたは独立したパスコン群によるデカップリング分離を行うべきです。

#### 2. 4 層スタックアップと高速差動・クロック配線
Espressif の公式ガイドラインでも ESP32-P4 アプリケーション基板は **4 層以上**が推奨されています。JLCPCB 等の標準 4 層スタックアップ（例：JLC04161H-7628 あるいは 3313 構成）を使う場合、**L1（Signal） / L2（Solid GND） / L3（Power + Low-speed） / L4（Signal + GND）** の構成が最も破綻しにくい選択です。

- **MIPI-CSI / DSI および USB 2.0 HS 差動ペア**: USB 2.0 HS は差動インピーダンス $90\,\Omega \pm 10\%$、MIPI D-PHY は $100\,\Omega \pm 10\%$ に整合させます。L2 のベタ GND プレーンを絶対にスリットで分断せず、差動ペア直下に連続したリターンパスを確保してください。
- **40 MHz 主水晶と 32.768 kHz 水晶**: 40 MHz 水晶の負荷容量 $C_L$ に対し、基板浮遊容量 $C_{\text{stray}}$（通常 $2\text{--}5\,\text{pF}$）を差し引いた外付け負荷コンデンサ $C_1 = C_2 \approx 2(C_L - C_{\text{stray}})$ を水晶パッド直近に配置し、周囲を GND ガードリングで囲んで高周波スイッチングノードから引き離します。
- **デカップリング戦略**: 各 `VDD` ピンごとに $0.1\,\mu\text{F}$（0402 または 0201、X7R/X5R）を最短距離・太短ビアで L2 GND に落とし、バルク容量として $10\,\mu\text{F}$〜$22\,\mu\text{F}$ を電源ブロック近傍に配置します。0402 パッケージを使うだけでも 0805 対比で寄生インダクタンス（ESL）を大きく抑えられ、数百 MHz 帯の高周波インピーダンスを低減できます。

#### 3. コンパニオン無線構成（ESP-Hosted）とブート・熱設計のハマりどころ
ESP32-P4 単体では無線を持たないため、IoT 機器として Wi-Fi 6 / BLE 5 を載せる場合は **ESP32-C6 を SDIO 2.0（4-bit モード、最大 40〜50 MHz）経由で接続する `esp-hosted-mcu` アーキテクチャ**が実務上の第一候補になります。ここで KiCad 設計時に見落としやすい実務上の落とし穴を 3 点押さえておきます。

1. **SDIO 信号線のプルアップと等長配線**: `SDIO_CMD` および `SDIO_D0`〜`SDIO_D3` には $10\,\text{k}\Omega$ 程度の外部プルアップ抵抗を配置し、`SDIO_CLK` との配線長差を $\pm 5\,\text{mm}$ 以内に揃えます。特に `SDIO_CLK` はリンギングしやすいため、ESP32-P4 の出力端直近に $22\,\Omega$〜$33\,\Omega$ の直列終端抵抗を入れておくと、初回試作での CRC エラー切り分けが格段に楽になります。
2. **コンパニオン側のリセット／ブート制御線**: ESP32-P4 の通常 GPIO 2 本を ESP32-C6 の `EN`（リセット）と `BOOT` に接続しておく設計を強く推奨します。量産や現場運用時に ESP32-P4 側からコンパニオンのファームウェアを OTA 更新・ハング時強制リセットできるかどうかは、保守性に直結します。
3. **熱設計とサーマルビアアレイ**: 400 MHz デュアルコア＋H.264 エンコードを連続稼働させるとパッケージ発熱が無視できなくなります。QFN パッケージ底面のサーマルパッドには $0.3\,\text{mm}$ ドリル径のサーマルビアを格子状（ピッチ $1.0\,\text{mm}$ 程度）に配置し、L2 および L4 の GND プレーンへ確実に熱を逃がします。はんだ吸い上げ（ウィッキング）を防ぐため、ビアのテント処理（Via Tenting）または樹脂埋め（Via-in-Pad）を基板製造仕様に明記してください。

また、ファームウェア側では **HP コア（400 MHz）と LP コア（40 MHz）の役割分担**を初期設計で明確に切っておくことが重要です。たとえば常時待機のセンサー監視やバッテリー電圧監視を LP コアへオフロードし、閾値超過やユーザー操作時のみ HP 電源ドメインを起床させる設計にすれば、高解像度 UI や動画処理のピーク性能と省電力待機の双方を無理なく両立できます。

---

## 【コラム1】回路設計・実装の実践ノウハウ

### 同期整流降圧 DC-DC のインダクタ選定と「ホットループ」最小化レイアウト

ESP32-P4 や STM32H7、さらにはステッピングモーター駆動ロジックを安定稼働させる土台は、結局のところ **3.3 V / 5 V 同期整流降圧（Buck）DC-DC コンバータ**の出来で決まります。IC のデータシート記載の「代表応用回路」をそのまま KiCad に写しただけでは、発振・過度なスイッチングリップル・周囲の I2S アナログ回路へのノイズ飛び込みを防げません。ここでは TI の定番アプリケーションノート（SLVA477B / SNVA021 / SLYT465）に基づき、定数計算の根拠と基板パターンの急所を整理します。

#### 1. インダクタ値と飽和電流 $I_{\text{sat}}$ の定量的選定
入力電圧 $V_{\text{IN}}$、出力電圧 $V_{\text{OUT}}$、スイッチング周波数 $f_{\text{sw}}$、最大負荷電流 $I_{\text{OUT(max)}}$ が与えられたとき、連続導通モード（CCM）におけるインダクタ電流リップル $\Delta I_L$ は、デューティ比 $D \approx V_{\text{OUT}} / V_{\text{IN}}$ として次式で与えられます。

$$
\Delta I_L = \frac{V_{\text{OUT}} \cdot (V_{\text{IN}} - V_{\text{OUT}})}{L \cdot f_{\text{sw}} \cdot V_{\text{IN}}}
$$

実務では、最大負荷電流の **20%〜40%**（$r = \Delta I_L / I_{\text{OUT(max)}} \approx 0.3$ 付近）を目安に必要インダクタンス $L$ を逆算します。

$$
L = \frac{V_{\text{OUT}} \cdot (V_{\text{IN}} - V_{\text{OUT}})}{\Delta I_L \cdot f_{\text{sw}} \cdot V_{\text{IN}}}
$$

たとえば $V_{\text{IN}} = 12\,\text{V}$、$V_{\text{OUT}} = 3.3\,\text{V}$、$I_{\text{OUT(max)}} = 2.0\,\text{A}$、$f_{\text{sw}} = 500\,\text{kHz}$ でリップル率 $r = 0.3$（$\Delta I_L = 0.6\,\text{A}$）を狙う場合、

$$
L = \frac{3.3 \times (12 - 3.3)}{0.6 \times 500 \times 10^3 \times 12} \approx 7.98\,\mu\text{H}
$$

となり、標準系列では **$6.8\,\mu\text{H}$ または $10\,\mu\text{H}$** が候補になります。ここで絶対に外してはならないのが **飽和電流 $I_{\text{sat}}$ の確認** です。定常ピーク電流は

$$
I_{L(\text{peak})} = I_{\text{OUT(max)}} + \frac{\Delta I_L}{2} = 2.0 + 0.3 = 2.3\,\text{A}
$$

ですが、起動時の突入電流や負荷ステップ応答、さらに **IC の過電流保護（電流制限値 $I_{\text{LIM}}$）が働く前にインダクタが磁気飽和すると $L$ が急落して暴走破壊につながる** ため、$I_{\text{sat}}$ は $I_{L(\text{peak})}$ に対して最低 1.3〜1.5 倍、理想的には IC の電流制限値 $I_{\text{LIM}}$ を上回るもの（上記例なら $I_{\text{sat}} \ge 3.5\text{--}4.5\,\text{A}$）を選定します。また、温度上昇定格電流 $I_{\text{rms}}$ も DCR による銅損 $P_{\text{Cu}} \approx I_{\text{OUT}}^2 \cdot R_{\text{DCR}}$ と併せて確認します。

#### 2. 出力コンデンサの「DC バイアス特性」による実効容量低下
出力リップル電圧 $\Delta V_{\text{OUT}}$ は容量成分と ESR 成分の和で近似できます。

$$
\Delta V_{\text{OUT}} \approx \Delta I_L \left( \frac{1}{8 f_{\text{sw}} C_{\text{eff}}} + R_{\text{ESR}} \right)
$$

ここで中級者でもよく踏む落とし穴が、**MLCC（積層セラミックコンデンサ）の DC バイアス特性** です。公称 $22\,\mu\text{F}$ / 定格 6.3 V / 0603 サイズ（X5R）の MLCC に $3.3\,\text{V}$ を印加すると、実効容量 $C_{\text{eff}}$ が公称値の **30%〜50% 程度（$7\text{--}11\,\mu\text{F}$）** まで激減する製品が珍しくありません。位相余裕が崩れて出力発振を招く原因になるため、0805/1206 の一回り大きいパッケージかつ耐圧 10 V〜16 V 品を選び、必ずメーカーの DC バイアス曲線で実効容量 $C_{\text{eff}}$ を確認してください。

#### 3. KiCad でのホットループ最小化とリンギング抑制
降圧コンバータで最大の放射ノイズ源となるのは、ハイサイド FET が ON/OFF する瞬間に急峻な $di/dt$ が流れる **入力ホットループ**（入力コンデンサ $C_{\text{IN}}$ → ハイサイド FET → ローサイド FET → $C_{\text{IN}}$ の GND）です。ループの寄生インダクタンス $L_{\text{loop}}$ により、スイッチノード（SW）には以下のリンギング・オーバーシュートが発生します。

$$
V_{\text{overshoot}} = L_{\text{loop}} \cdot \frac{di}{dt}
$$

KiCad でレイアウトする際は、以下の 4 箇条を機械的に徹底するだけでノイズ性能が劇的に改善します。

1. **$C_{\text{IN}}$（特に $0.1\,\mu\text{F}$ + $10\,\mu\text{F}$）を IC の `VIN` ピンと `PGND` ピンの同一面・最短距離に配置**し、ホットループ面積を数 $\text{mm}^2$ レベルまで押し潰す。
2. **SW ノード（インダクタ接続ポリゴン）は必要最小面積に留める**: 大電流が流れるため太くしたくなりますが、面積を広げすぎると高 $dv/dt$ のパッチアンテナとして静電結合ノイズをばらまきます。インダクタを IC の SW ピン直近に寄せ、銅箔は「短く・太く・コンパクト」にまとめます。
3. **L2 に途切れのないベタ GND を敷く**: ホットループ直下に L2 GND プレーンがあると、渦電流による逆磁界でループインダクタンスが大幅にキャンセルされます。
4. **帰還（FB）分圧抵抗は IC の FB ピン直近に置き、出力電圧のセンス配線は出力コンデンサの終端から SW ノード・インダクタを避けて引き回す**（インダクタ直下を FB 配線が通過すると磁気結合でジッタや誤動作の原因になります）。

---

## 【コラム2】特定領域の深掘り＆プロジェクトアイデア

### ESP32-P4 における多チャンネル I2S / TDM クロック設計と実装の罠

マイコンでマイクアレイや多チャンネル DAC を扱う際、2ch ステレオの標準 I2S から一歩踏み込んで **TDM（Time Division Multiplexing：時分割多重）** を使うと、わずか 4 本の信号線（`MCLK`, `BCLK`, `WS`, `DIN/DOUT`）で 8ch や 16ch のデジタル音声を同期伝送できます。ESP32-P4 は高性能 I2S/TDM コントローラを複数系統備え、TDM8 / TDM16 のマスター・スレーブ動作にネイティブ対応しています。

#### ビットクロック周波数と APLL 選定の計算
サンプルレート $f_s$、1 フレームあたりのスロット数 $N_{\text{slot}}$、1 スロットあたりのビット幅 $W_{\text{slot}}$ とすると、ビットクロック $f_{\text{BCLK}}$ は次式になります。

$$
f_{\text{BCLK}} = f_s \times N_{\text{slot}} \times W_{\text{slot}}
$$

たとえば $f_s = 48\,\text{kHz}$、TDM8（$N_{\text{slot}} = 8$）、32-bit スロット（$W_{\text{slot}} = 32$）の場合、

$$
f_{\text{BCLK}} = 48\text{ kHz} \times 8 \times 32 = 12.288\,\text{MHz}
$$

となります。ここでクロック源の選択が音質と同期精度を左右します。

- **`I2S_CLK_SRC_XTAL`（40 MHz 水晶分周）の限界**: $40\,\text{MHz} / 12.288\,\text{MHz} \approx 3.2552\dots$ のように非整数比になるため、整数＋分数分周によるジッタやわずかなサンプルレート誤差が生じ、外部オーディオコーデックの PLL ロック外れや周期クリックノイズの温床になります。
- **`I2S_CLK_SRC_APLL`（専用 Audio PLL）の採用と競合トラップ**: ESP32-P4 の専用 fractional PLL である APLL を使えば、$f_{\text{MCLK}} = 256 f_s = 12.288\,\text{MHz}$（または $24.576\,\text{MHz}$）を高精度・低ジッタで生成できます。ただし **EMAC（Ethernet）等の他ペリフェラルが APLL を占有・ロックしている構成では、実行時の動的なサンプルレート変更が失敗する**点に注意が必要です。システム全体で APLL の利用者を事前に棚卸ししてください。
- **MCLK ピン割当と信号品質の注意点**: 同一 I2S コントローラ内で TX/RX は独立チャネルを持ちますが、物理外部ピンへの `MCLK` 出力は 1 コントローラにつき 1 チャネル側に紐づく制約があります。ADC 側と DAC 側で異なる MCLK 周波数を出したい場合は、必ず別の I2S コントローラ（例：`I2S_NUM_0` と `I2S_NUM_1`）へ分離してください。また 12.288 MHz〜24.576 MHz の矩形波は高調波が鋭いため、ESP32-P4 の GPIO 出力直近に **$22\,\Omega\text{--}33\,\Omega$ の直列ダンピング抵抗**を挿入し、反射とオーバーシュートを抑えるのが定石です。

#### ESP-IDF における TDM8 + APLL 初期化コード例

```c
#include "driver/i2s_tdm.h"
#include "esp_check.h"

esp_err_t init_tdm8_rx_apll(i2s_chan_handle_t *rx_handle_out) {
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan_cfg.dma_desc_num = 8;
    chan_cfg.dma_frame_num = 256; // 48kHz時 約5.3ms/フレームで遅延と割込負荷を両立
    ESP_RETURN_ON_ERROR(i2s_new_channel(&chan_cfg, NULL, rx_handle_out), "TDM", "new_channel failed");

    i2s_tdm_config_t tdm_cfg = {
        .clk_cfg = {
            .sample_rate_hz = 48000,
            .clk_src = I2S_CLK_SRC_APLL,
            .mclk_multiple = I2S_MCLK_MULTIPLE_256, // MCLK = 12.288 MHz
        },
        .slot_cfg = I2S_TDM_PHILIPS_SLOT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_32BIT,
            I2S_SLOT_MODE_STEREO,
            I2S_TDM_SLOT0 | I2S_TDM_SLOT1 | I2S_TDM_SLOT2 | I2S_TDM_SLOT3 |
            I2S_TDM_SLOT4 | I2S_TDM_SLOT5 | I2S_TDM_SLOT6 | I2S_TDM_SLOT7
        ),
        .gpio_cfg = {
            .mclk = GPIO_NUM_20,
            .bclk = GPIO_NUM_21,
            .ws   = GPIO_NUM_22,
            .dout = I2S_GPIO_UNUSED,
            .din  = GPIO_NUM_23,
            .invert_flags = { .mclk_inv = false, .bclk_inv = false, .ws_inv = false },
        },
    };
    tdm_cfg.slot_cfg.total_slot = 8;

    ESP_RETURN_ON_ERROR(i2s_channel_init_tdm_mode(*rx_handle_out, &tdm_cfg), "TDM", "init_tdm failed");
    return i2s_channel_enable(*rx_handle_out);
}
```

#### 次に作ってみたくなる応用プロジェクトアイデア
**「ESP32-P4 + TDM8 MEMS マイクアレイによるリアルタイム音源定位・異常音スペクトログラム HUD」**

- **ハードウェア構成**: 自作の 4 層 KiCad 基板上に、ESP32-P4、円形配置した 4〜8 個の TDM 対応デジタル MEMS マイク（例：ICS-52000 等のデイジーチェーン構成）、同期整流降圧 3.3 V 電源（ホットループ最小化＋アナログ/マイク側への LDO あるいはフェライトフィルタ分離）、および MIPI-DSI 液晶パネルを統合します。
- **ファームウェア構成**: Core 0 の DMA 受信タスクで 48 kHz / 8ch の PCM データをリングバッファに流し込み、Core 1 で `Xai` SIMD 拡張を活かした GCC-PHAT（遅延和ビームフォーミング）と FFT を実行。音源方向とリアルタイム・スペクトログラムを MIPI-DSI 画面へ 60 fps 描画し、異常音検知時だけ USB 2.0 HS 経由で生 8ch WAV データを PC へ高速ダンプします。
- **学びの広がり**: 「高速デジタル基板の 4 層レイアウト」「低ノイズ降圧電源設計」「TDM クロックのジッタ対策」「デュアルコア RISC-V での DSP 並列処理」を 1 台の工作物で総復習できるため、中級者から一歩抜け出すための総合演習として最適です。

---

## 参考文献・使用ソース

- [ESP32-P4 Series Datasheet (PDF) — Espressif Systems](https://www.espressif.com/sites/default/files/documentation/esp32-p4_datasheet_en.pdf)
- [ESP32-P4 Hardware Design Guidelines — Espressif Documentation](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32p4/)
- [Espressif Reveals ESP32-P4: A High-Performance MCU with Numerous IO-Connectivity and Security Features — Espressif News](https://www.espressif.com/en/news/ESP32-P4)
- [ESP32-P4 SoC Product Overview — Espressif Systems](https://www.espressif.com/en/products/socs/esp32-p4)
- [Inter-IC Sound (I2S) API Reference (ESP32-P4) — ESP-IDF Programming Guide](https://docs.espressif.com/projects/esp-idf/en/latest/esp32p4/api-reference/peripherals/i2s.html)
- [ESP32-P4 Coverage & Development Board News — CNX Software](https://www.cnx-software.com/?s=ESP32-P4)
- [Basic Calculation of a Buck Converter's Power Stage (SLVA477B, PDF) — Texas Instruments](https://www.ti.com/lit/an/slva477b/slva477b.pdf)
- [AN-1149 Layout Guidelines for Switching Power Supplies (SNVA021, PDF) — Texas Instruments](https://www.ti.com/lit/an/snva021/snva021.pdf)
- [Controlling Switch-Node Ringing in Synchronous Buck Converters (SLYT465, PDF) — Texas Instruments](https://www.ti.com/lit/an/slyt465/slyt465.pdf)
