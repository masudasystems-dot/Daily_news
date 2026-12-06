---
title: "STM32N6徹底解剖：800MHz Cortex-M55＋600 GOPS NPUの外部XIP設計と、シャント抵抗ケルビン配線・TMC2209 UART動的電流制御"
date: 2026-12-07
tags:
  - STM32N6
  - Edge-AI
  - 電流センス
  - モーター制御
  - TMC2209
readingTime: "12 min"
description: "STMicroelectronicsのNPU内蔵マイコン「STM32N6」の800MHz Cortex-M55・4.2MB SRAM・フラッシュレス外部xSPI設計を解剖し、低抵抗シャントの4端子ケルビン配線とTMC2209のStealthChop2/SpreadCycle UART制御まで実践解説します。"
---

## 【メイン】最新技術ニュース・新製品ディープダイブ

### 内蔵Flashを捨てて 600 GOPS NPU と 4.2 MB SRAM に振り切った「STM32N6」

STMicroelectronics の **STM32N6 シリーズ** は、従来の汎用 STM32（H7 / F7 系）の延長線上にあるようでいて、設計思想を大きく転換したエッジ AI・コンピュータビジョン特化型マイクロコントローラです。最大の特徴は、Arm Cortex-M55（最大 **800 MHz**）に加えて ST 独自のニューラルネットワーク推論アクセラレータ **Neural-ART NPU（最大 600 GOPS、約 3 TOPS/W クラス）** をワンチップに統合しつつ、**チップ内蔵の大容量プログラム Flash を持たず、外部高速シリアルメモリ（xSPI）からのブート／XIP（eXecute-In-Place）と 4.2 MB の大容量内蔵 SRAM を前提としたメモリ階層**を採用した点にあります。

コア側の演算基盤も抜かりありません。Cortex-M55 は Arm Helium（MVE：M-Profile Vector Extension）に対応し、NPU に乗らない前処理・後処理（FFT、フィルタリング、座標変換、量子化前処理など）を SIMD 命令で高速化できます。浮動小数点ユニット（FPU）は IEEE 754 準拠の半精度（FP16）・単精度（FP32）・倍精度（FP64）をすべてサポートし、さらにリアルタイム制御ループのジッタを排除するための **128 KB Data TCM** および **64 KB Instruction TCM（ECC 付き）** と、32 KB I-Cache / 32 KB D-Cache を備えます。

メモリと映像系の構成は、従来の MCU では外付け FPGA や Linux SoC が担っていた領域へ踏み込んでいます。

- **4.2 MB の連続アドレス内蔵 SRAM**: 複数バンク構成により、Cortex-M55・Neural-ART NPU・カメラ ISP・2.5D GPU（NeoChrom）がバス競合を抑えながら並列アクセスできる設計です。さらに VBAT ドメインに 8 KB のバックアップ SRAM を持ちます。
- **映像・グラフィックス専用パイプライン**: MIPI CSI-2 およびパラレルカメラ入力を受けるハードウェア **ISP（Image Signal Processor）** を内蔵し、欠陥画素補正や色空間変換を CPU 負荷ゼロで処理できます。加えて **NeoChrom 2.5D GPU**、ハードウェア JPEG コーデック、型番によっては H.264 エンコーダまで統合しています。
- **高水準のセキュリティ**: Arm TrustZone が Cortex-M55 だけでなく NPU 側にも拡張されており、外部 Flash からの暗号化ブート・オンザフライ復号と組み合わせることで、モデル重みデータやファームウェアの抜き取り対策（SESIP3 / PSA Level 3 ターゲット）をハードウェアで完結できます。

### 従来マイコン（STM32H7 / ESP32-P4）とのアーキテクチャ比較

ハードウェア選定時に迷いやすい STM32H743 系および ESP32-P4 と、基板設計・メモリ構造の視点で比較します。

| 比較項目 | STM32N6（N6x7 系） | STM32H743 / H750 系 | ESP32-P4 |
| --- | --- | --- | --- |
| CPU コア / 最大周波数 | Arm Cortex-M55 (Helium) / **800 MHz** | Arm Cortex-M7 / 480 MHz | Dual RISC-V (RV32IMAFC + Xai) / 400 MHz |
| 専用 AI アクセラレータ | **ST Neural-ART NPU（最大 600 GOPS）** | なし（CMSIS-NN CPU 実行） | なし（Xai SIMD 拡張） |
| 内蔵 SRAM | **4.2 MB**（＋TCM / 8 KB Backup） | 最大 1 MB（TCM 含む） | 768 KB HP L2MEM + LP SRAM |
| プログラム格納 | **外部 xSPI（8/16-bit）Flash 前提** | 内蔵 Flash（128 KB〜2 MB） | 外付け / SIP Flash |
| カメラ / 映像処理 | MIPI CSI-2 + **ハードウェア ISP**, NeoChrom 2.5D, H.264/JPEG | DCMI + LTDC（ISP なし） | MIPI CSI/DSI, ISP, H.264/JPEG |
| 主な得意領域 | リアルタイム物体検出・異常検知・高機能 HMI | 高速モーター制御・計測器・産業制御 | 音声＋映像マルチメディア・低コスト HMI |

STM32N6 が画期的なのは、「Linux の起動待ち（数秒〜十数秒）や複雑な DDR3/DDR4 の等長配線・PMIC 電源シーケンスを避けながら、リアルタイム物体検出やセグメンテーションを数百 ms〜数十 ms オーダーで回せる」点です。一方で、**内蔵 Flash がない**という構造は、KiCad で独自基板を設計する際に従来の STM32 とは異なる注意点を要求します。

### 自作基板・KiCad 設計時に押さえるべき 4 つの実務ポイント

#### 1. 外部 xSPI（Octal / Hexadeca-SPI）Flash と PSRAM の配線・ブート設計
STM32N6 は外部 xSPI（8-bit または 16-bit）インタフェースからコードを実行（XIP）または 4.2 MB SRAM へロードして起動します。Octal-SPI NOR Flash や HyperRAM / xSPI PSRAM を 100 MHz〜200 MHz 帯（DTR：Double Transfer Rate）で安定動作させるには、以下の物理設計が不可欠です。

- **最短・等長配線と基準プレーン**: `CLK`、`DQS`（Data Strobe）、および `IO0`〜`IO7`（または `IO15`）は、L2 の途切れないベタ GND プレーン直上の同一層（またはビア最小）で引き回し、スキューを抑えるためグループ内配線長差を数 mm 以内（理想は $\pm 1\text{--}2\,\text{mm}$ 程度）に揃えます。
- **DQS ピンの扱い**: 高速 DTR モードではメモリ側が返すデータストローブ（`DQS`）を基準にサンプリングします。`DQS` 配線はデータ線群と必ず同等の配線長・インピーダンス（通常シングルエンド $50\,\Omega$ 目標）で設計してください。
- **ブートピンと初回書き込み経路の確保**: 内蔵 Flash がないため、基板立ち上げ時はブートピン設定によるシリアル／USB ブートローダ経由での外部 Flash 書き込み、または SWD + External Loader（STM32CubeProgrammer 用フラッシュローダ）が必須になります。試作基板では `BOOT0` / `BOOT1` の切替スイッチ（またはジャンパ）と SWD コネクタ（`SWDIO`, `SWCLK`, `NRST`, `SWO`）を必ず引き出しておきます。

#### 2. 800 MHz コア＋NPU 稼働時の電源インピーダンス（PDN）設計
NPU が 600 GOPS でバースト推論を走らせる瞬間、`VDD_CORE`（コア電源ドメイン）には急峻なステップ電流（$di/dt$）が流れます。電源インピーダンス $Z_{\text{PDN}}$ が高いと、一時的な電圧ドロップ $\Delta V = Z_{\text{PDN}} \cdot \Delta I$ がブラウンアウト閾値を叩き、NPU 推論開始直後だけ不可解なハードフォルトやリセットが起きる典型的なトラブルに陥ります。

- **多層基板（6 層以上推奨、小規模試作でも 4 層最低限）と BGA デカップリング**: パッケージ直下（裏面）に 0201 / 0402 の低 ESL セラミックコンデンサ（$0.1\,\mu\text{F}$〜$1\,\mu\text{F}$）を密集配置し、電源ピンと GND ピンを最短ビアで内層プレーンへ落とします。
- **コア電源用同期降圧コンバータの応答性**: `VDD_CORE` を外部 DC-DC（または内蔵 SMPS 構成）で生成する際は、単なる定常電流容量だけでなく**負荷過渡応答（Load Transient Response）**をデータシートで確認し、低 ESR MLCC を複数並列にして数 MHz〜数十 MHz 帯のインピーダンスピークを潰します。

#### 3. 1.8 V / 3.3 V I/O 電圧ドメインの混在管理
高速な xSPI メモリや MIPI CSI-2 イメージセンサの多くは **1.8 V I/O** を前提としており、一方で既存センサーモジュールやデバッグ UART、モータードライバのロジックは **3.3 V** であるケースが大半です。STM32N6 側の各電源ドメイン（`VDDIOx`）の電圧設定を回路図段階で明確に分離し、1.8 V ドメインと 3.3 V ドメインを跨ぐ信号線には方向性または自動双方向レベルシフタ（I2C なら MOSFET 型、高速 SPI なら方向制御付きバッファ IC）を明示的に挟んでください。

---

## 【コラム1】回路設計・実装の実践ノウハウ

### 低抵抗シャントと「4端子ケルビン配線」による高精度電流センス

モータードライバの相電流制御、バッテリー充放電監視、あるいは DC-DC の過電流保護で $5\,\text{m}\Omega$〜$50\,\text{m}\Omega$ 程度の低抵抗シャント抵抗を使う際、「データシート通りのゲイン計算をしたのに、実測値が 20%〜50% もズレる・温度で大きくドリフトする」という現象は中級者が必ず一度は踏む罠です。原因の大半は **銅箔パターンおよびはんだフィレットの寄生抵抗** にあります。

#### 1. 銅箔 1 mm が生む致命的な誤差の定量計算
標準的な $1\,\text{oz}$（厚さ $t \approx 35\,\mu\text{m}$）銅箔のシート抵抗は室温（$25\,^\circ\text{C}$）で約 $R_{\square} \approx 0.49\,\text{m}\Omega/\square$ です。幅 $W = 1\,\text{mm}$、長さ $L = 4\,\text{mm}$ の配線があるだけで、

$$
R_{\text{trace}} = R_{\square} \cdot \frac{L}{W} \approx 0.49\,\text{m}\Omega \times 4 \approx 1.96\,\text{m}\Omega
$$

もの直列抵抗が乗ります。さらに銅の抵抗温度係数（TCR）は約 $+3,900\,\text{ppm}/^\circ\text{C}$ と極めて大きいため、大電流で基板が $+50\,^\circ\text{C}$ 温度上昇するだけで銅箔抵抗はさらに約 **+20%** 増加します。もし $R_{\text{shunt}} = 10\,\text{m}\Omega$ のシャント抵抗に、左右合計 $3\,\text{m}\Omega$ 分の銅箔・はんだ抵抗が測定ループへ直列に混入していれば、それだけで **+30% のゲイン誤差＋激しい温度ドリフト** が発生します。

#### 2. 2端子シャント抵抗でもできる「擬似4端子ケルビンフットプリント」
理想は 4 端子（フォース端子 2 本＋センス端子 2 本）の専用シャント抵抗を使うことですが、手元の 2 端子チップ抵抗（1206 / 2512 等）でも、Analog Devices や TI のアプリケーションノートが推奨する **内側引き出しのケルビン配線** を KiCad で実装すれば誤差を劇的に抑えられます。

- **大電流パス（Force）**: パッドの**外側**から太いポリゴンで対称に引き出す。電流分布の偏りを防ぐため、左右の銅箔幅・形状をなるべく対称にする。
- **検出配線（Sense `IN+` / `IN-`）**: パッドの**内側（抵抗体本体の直近・対向辺の中央）**から細い差動ペア（例：幅 $0.15\text{--}0.2\,\text{mm}$）として引き出し、シャント抵抗直下で左右対称に束ねて電流センスアンプ（INA240 / INA181 等）の入力ピンへ最短配線する。
- **差動フィルタの配置**: スイッチングノイズ除去用の RC 差動フィルタ（例：$R_f = 10\,\Omega$、$C_{\text{diff}} = 10\,\text{nF}$〜$100\,\text{nF}$）は、シャント側ではなく**電流センスアンプの入力ピン直近**に配置します。これにより、長い配線上で拾ったコモンモード／ディファレンシャルノイズを IC 入力直前で確実に減衰させられます。

```text
   大電流 IN ══════╗           ╔══════ 大電流 OUT
                   ║  [SHUNT]  ║
                   ╚═╦═══════╦═╝
                     │       │   ← パッド内側中央から細い差動ペアで引き出す
                     ▼       ▼
                  (IN+)     (IN-) → 電流センスアンプ直近の RC フィルタへ
```

KiCad では、シャント抵抗専用に「パッドをフォース領域とセンス領域に視覚的に分けたカスタムフットプリント」あるいはネットタイ（`NetTie_2`）を 1 つ登録しておくと、DRC 違反を起こさず量産品質のケルビン配線を再利用できます。

---

## 【コラム2】特定領域の深掘り＆プロジェクトアイデア

### TMC2209 の StealthChop2 / SpreadCycle 切替と UART 動的電流制御

ロボット関節や精密 XY ステージ、静音カメラ雲台などで定番のステッピングモータードライバ **TMC2209**（Analog Devices / 旧 Trinamic）は、単なる `STEP` / `DIR` パルス入力のスタンドアロン運用だけでなく、**1 線式 UART（Half-Duplex）** でマイコンと接続することで本来の性能を引き出せます。

#### 1. `VREF` 調整の限界と UART 電流設定式
スタンドアロン運用では基板上の半固定抵抗（`VREF`）をテスターで回して電流を決めますが、温度や接触抵抗のドリフトが避けられず、停止中（ホールド時）と加速中（ラン時）で電流を柔軟に変えられません。UART 制御へ移行すると、`IHOLD_IRUN` レジスタの 5-bit スケール値 `CS`（0〜31）によって RMS 電流をソフトウェアで精密制御できます。フルスケール電圧 $V_{\text{FS}} \approx 0.325\,\text{V}$（`vsense = 0` 時、または高感度 `vsense = 1` 時は約 $0.180\,\text{V}$）に対し、代表的な RMS 電流式は次のようになります。

$$
I_{\text{RMS}} = \frac{\text{CS} + 1}{32} \cdot \frac{0.325\,\text{V}}{R_{\text{sense}} \cdot \sqrt{2}}
$$

たとえば $R_{\text{sense}} = 0.11\,\Omega$ のモジュールで `CS = 20` と設定すると、

$$
I_{\text{RMS}} \approx \frac{21}{32} \cdot \frac{0.325}{0.11 \times 1.414} \approx 1.37\,\text{A}
$$

となります。起動時や高負荷加速時だけ `IRUN = 22` に上げ、静止時は `IHOLD = 6`（約 30% 電流）へ落とすだけで、モーターとドライバの発熱を劇的に削減できます（電力損失は $I^2 R$ に比例するため、電流を半分にすると発熱は **1/4** になります）。

#### 2. StealthChop2 と SpreadCycle のハイブリッド運用
- **StealthChop2（電圧制御 PWM チョッパ）**: 低速〜中速域で耳障りな可聴域の励磁音をほぼ無音化できます。ただし高速域では逆起電力（Back-EMF）の上昇に追従しづらく、急加減速で脱調しやすくなります。
- **SpreadCycle（サイクル毎のスマート混合減衰チョッパ）**: 電流応答性と高トルク性能に優れ、高速回転・高負荷でも脱調しにくい反面、低速域でわずかな駆動音が出ます。
- **実務の最適解（`TPWMTHRS` レジスタ）**: 両者は排他ではなく、ステップ周期閾値 **`TPWMTHRS`** を設定することで、**低速は StealthChop2 で無音駆動、一定速度を超えたら自動的に SpreadCycle へシームレス切替** が可能です。さらに StallGuard4 を併用すれば、リミットスイッチなしのセンサーレス原点復帰や、異常負荷（挟み込み）検知も UART 経由で実装できます。

#### UART 1線接続（PDN_UART）のハードウェア＆CRC8 実装ポイント
マイコンの標準 UART（`TX` / `RX` 2本）を TMC2209 の 1 本の `PDN_UART` ピンへ繋ぐ場合、**`TX` ラインに $1\,\text{k}\Omega$ の直列抵抗を入れて `RX` と結線**するのが公式データシート準拠の定石です（これにより送信時のドライバ衝突を防ぎ、応答フレームをそのまま `RX` で受信できます）。以下は TMC2209 の Write Datagram（8 バイト、LSB-first CRC8）を生成する C コード例です。

```c
#include <stdint.h>
#include <stddef.h>

static uint8_t tmc2209_crc8(const uint8_t *data, size_t len) {
    uint8_t crc = 0;
    for (size_t i = 0; i < len; i++) {
        uint8_t cur = data[i];
        for (int b = 0; b < 8; b++) {
            if (((crc >> 7) ^ (cur & 0x01)) != 0) {
                crc = (uint8_t)((crc << 1) ^ 0x07);
            } else {
                crc = (uint8_t)(crc << 1);
            }
            cur >>= 1;
        }
    }
    return crc;
}

// TMC2209 レジスタ書き込みフレーム（8 bytes）を組み立てる
void tmc2209_build_write_frame(uint8_t slave_addr, uint8_t reg_addr, uint32_t value, uint8_t out[8]) {
    out[0] = 0x05;                          // Sync nibble
    out[1] = slave_addr & 0x03;             // MS1/MS2 で設定したアドレス (0..3)
    out[2] = reg_addr | 0x80;               // Write bit = 1
    out[3] = (uint8_t)((value >> 24) & 0xFF);
    out[4] = (uint8_t)((value >> 16) & 0xFF);
    out[5] = (uint8_t)((value >> 8) & 0xFF);
    out[6] = (uint8_t)(value & 0xFF);
    out[7] = tmc2209_crc8(out, 7);
}
```

#### 次に作ってみたくなる応用プロジェクトアイデア
**「STM32N6 + TMC2209 2軸ジンバルによる完全スタンドアロン静音オブジェクトトラッカー」**

- **構成アイデア**: STM32N6 側で MIPI CSI-2 カメラ映像を Neural-ART NPU（量子化 YOLO / 顔・対象検出モデル）で 30〜60 fps 推論し、画面中央からの偏差 $(e_x, e_y)$ を PID 制御器へ入力。UART で接続した 2 基の TMC2209（Pan / Tilt 軸、アドレス `0` と `1` を 1 本の UART バスでデイジーチェーン）に対し、追従速度に応じて `IRUN` と `TPWMTHRS` を動的調整しながら駆動します。
- **基板設計の腕試し**: 電源入力部には本コラムの **4 端子ケルビン配線シャント抵抗＋電流センスアンプ** を載せ、モーター 2 軸の総消費電流と異常ストール電流を STM32 の ADC でリアルタイム監視・緊急停止できるようにします。「高速デジタル（xSPI / MIPI）」「精密アナログ（ケルビン電流計測）」「大電流モーター制御（TMC2209）」の 3 ドメインを 1 枚の 4〜6 層基板上でノイズ分離しながら同居させる、中級者にとって最高のステップアップ題材になります。

---

## 参考文献・使用ソース

- [STM32N6 Series — STMicroelectronics Official Product Page](https://www.st.com/en/microcontrollers-microprocessors/stm32n6-series.html)
- [Optimize High-Current Sensing Accuracy by Improving Pad Layout of Low-Value Shunt Resistors — Analog Devices (Analog Dialogue)](https://www.analog.com/en/resources/analog-dialogue/articles/optimize-high-current-sensing-accuracy.html)
- [Current Sense Amplifiers Overview & TI Precision Labs — Texas Instruments](https://www.ti.com/amplifier-circuit/current-sense/overview.html)
- [TMC2209 SilentStepStick / Stepper Motor Driver Product Page & Datasheet — Analog Devices (Trinamic)](https://www.analog.com/en/products/tmc2209.html)
