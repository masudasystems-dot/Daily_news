---
title: "NXP MCX W70 / KW43徹底解剖：Bluetooth Channel Sounding＋LCE測距と4層混載GND・CAN-FD終端設計"
date: 2026-12-08
tags:
  - NXP
  - Bluetooth-Channel-Sounding
  - RF設計
  - PCBレイアウト
  - CAN-FD
readingTime: "12 min"
description: "Bluetooth 6.x Channel SoundingとLCEを統合したNXP MCX W70 / KW43の測距原理と基板設計要点を解剖し、4層混載GNDリターンパス最適化とCAN-FDスプリット終端・ビットタイミング設計を実践解説します。"
---

## 【メイン】最新技術ニュース・新製品ディープダイブ

### Bluetooth Channel Sounding と LCE を統合した NXP「MCX W70 / KW43」

NXP Semiconductors のワイヤレス MCU **MCX W70**（産業・スマートホーム IoT 向け）および **KW43**（AEC-Q100 Grade 2 準拠の車載向け）は、**Bluetooth 6.x の中核機能である Bluetooth Channel Sounding（BCS）** をネイティブ統合したデュアルコア製品群です。従来の RSSI 測距は人体遮蔽やマルチパス反射で誤差が大きく、中継器によるリレー攻撃にも脆弱でした。

両ファミリは **96 MHz Arm Cortex-M33（アプリケーション用）＋専用 96 MHz Arm Cortex-M33（無線サブシステム／NBU 用）** に加え、測距演算をハードウェアで処理する **Localization Compute Engine（LCE）** を統合しています。メモリは最大 **1.5 MB Flash**・**256 KB SRAM**（＋LCE-Lite 用 20 KB RAM）を備え、**EdgeLock セキュリティ基盤**（AES / SHA / ECC / RSA、TRNG、PSA / SESIP Level 3 ターゲット）を実装します。MCX W70 は BLE 6.x に加え Thread / Zigbee / Matter に対応し、KW43 はデジタルキー向けに CAN-FD / LIN を備えます（MCX W70 側にも CAN-FD 対応構成があり、車載向け評価ボード **KW43-LOC**〔搭載デバイス：`KW43B43ZC7`〕が MCUXpresso SDK で提供されています）。

### PBR＋RTT ハイブリッド測距の原理と LCE の役割

Bluetooth Channel Sounding は 2.4 GHz ISM 帯の **72 チャネル（1 MHz 間隔）** をホッピングし、2 手法の併用で **20〜50 cm クラスの測距精度** と高いリレー攻撃耐性を両立します。

- **PBR (Phase-Based Ranging)**: 複数周波数 $f$ の連続波トーンを往復交換し、距離 $d$ に応じた位相変化 $\Delta\phi$ の周波数勾配から距離を算出します。

$$
d = \frac{c}{4\pi} \cdot \frac{\Delta\phi}{\Delta f}
$$

光速 $c \approx 3.0 \times 10^8\,\text{m/s}$、$\Delta f = 1\,\text{MHz}$ のとき一意測距上限は $d_{\max} = c / (2\Delta f) = 150\,\text{m}$ となり、72 チャネルの周波数ダイバーシティでマルチパス干渉を抑圧します。
- **RTT (Round-Trip Time)**: 暗号化ランダムシーケンスの往復時間を測定し、PBR の整数波長あいまい性解消と距離偽装の検知を担います。
- **最大 4 アンテナパスと LCE**: 1×4 や 2×2 の空間ダイバーシティで金属反射の多い環境でも直接波を分離します。複素位相の逆変換を CPU で回すと消費電力と遅延が増大するため、**LCE へのオフロード**が電池駆動機器での実用性を支えます。

### 同世代 Bluetooth Channel Sounding MCU との仕様比較

同じく Bluetooth 6.0 Channel Sounding に対応する Nordic Semiconductor の **nRF54L15** とハードウェア設計観点で比較します。

| 比較項目 | NXP MCX W70 | NXP KW43 | Nordic nRF54L15 |
| --- | --- | --- | --- |
| メインコア | Cortex-M33 (96 MHz) | Cortex-M33 (96 MHz) | Cortex-M33 (128 MHz) |
| サブ / 無線コア | Cortex-M33 NBU (96 MHz) | Cortex-M33 NBU (96 MHz) | RISC-V コプロセッサ (128 MHz) |
| 測距支援 HW | **専用 LCE 統合** | **専用 LCE 統合** | Radio HW＋CPU 処理 |
| Flash / SRAM | 最大 1.5 MB / 256 KB | 最大 1.5 MB / 256 KB | 1.5 MB NVM / 256 KB RAM |
| 無線規格 | BLE 6.x (CS), Thread, Zigbee, Matter | BLE 6.x (CS), Generic FSK | BLE 6.0 (CS), Thread, Zigbee, Matter |
| CAN-FD | あり（構成による） | **あり（＋LIN / AEC-Q100 G2）** | なし（外付け SPI または nRF54H 系） |
| パッケージ例 | QFN48 (7×7 mm) / MAPBGA64 | 車載 QFN / BGA 系 | QFN / WLCSP 系 |

MCX W70 / KW43 の強みは **LCE による低遅延測距** と **1 チップへの CAN-FD 統合** にあります。車載・AGV の制御バスへ無線測距ノードを直結する際に外付け CAN コントローラを削減できます。なお両製品は先行評価段階のため、PHY 別の確定 TX 出力・RX 感度や詳細ピン配置は NXP の正式データシート公開値を必ず確認してください。

### KiCad 基板設計で押さえるべき 3 つの要点

1. **50 Ω 給電線とマルチアンテナ位相整合**: 最大 4 パス切替では、RF ポートから $\pi$ 型整合回路・RF スイッチ・各アンテナまでを $50\,\Omega$ コプレーナ導波路（CPWG）で最短配線し、分岐間の寄生容量差を抑えます。アンテナ直下の全層銅箔抜き（Keep-out）も必須です。
2. **基準水晶の安定度と配置**: PBR は往復位相を基準発振器に対して計測するため、水晶の周波数偏差と位相雑音が直接測距誤差になります。水晶と負荷容量は MCU 直近にまとめ、高速デジタル線から隔離します。
3. **1.71〜3.6 V 内蔵 DC-DC と RF 電源分離**: 内蔵 DC-DC のスイッチングノイズが VCO や PA へ回り込むと位相雑音が劣化します。インダクタ電流ループを最小化し、RF 電源ピン直近に 0402 低 ESL コンデンサを独立配置します。

---

## 【コラム1】回路設計・実装の実践ノウハウ

### 4層混載基板の GND プレーン設計とリターンパス最適化

2.4 GHz 無線・CAN-FD・アナログ回路を 1 枚の 4 層基板に混載する際、**「ノイズ分離のために内層 GND を AGND / DGND / RF-GND へスリット分割する」** のは典型的な失敗です（TI SZZA009）。

DC〜数 kHz の帰還電流は最小抵抗経路を通りますが、数十 kHz〜GHz 帯では $Z = R + j\omega L$ の誘導成分が支配的になり、**リターン電流は信号線直下の L2 GND に集中** します。スリットを跨ぐ配線があると帰還電流が大きく迂回し、ループ面積 $A$ の拡大に伴って放射電界 $E \propto f^2 \cdot I \cdot A$ が急増します。

実務では **L1（Signal/RF）/ L2（単一ベタ GND）/ L3（Power）/ L4（Signal/GND）** とし、プレーン分割ではなく **「単一 GND＋機能ブロックの空間ゾーニング」** で帰還電流の交差を防ぎます。具体的には RF 部・DC-DC 部・アナログ部を基板上の別エリアへ隔離配置し、デジタル配線がアナログ領域へ侵入しないようレイアウトします。2.45 GHz の FR-4（$\varepsilon_{\text{eff}} \approx 3.3$）における管内波長は、

$$
\lambda_g = \frac{c}{f\sqrt{\varepsilon_{\text{eff}}}} \approx \frac{3.0 \times 10^8}{2.45 \times 10^9 \times \sqrt{3.3}} \approx 67.4\,\text{mm}
$$

であり、共振防止の $\lambda_g / 20 \approx 3.4\,\text{mm}$ を下回る **1.5〜2.0 mm 間隔** で CPWG 両脇に GND ビアフェンスを配置します。信号が L1↔L4 へ層遷移する箇所にも GND リターンビアを隣接配置してください。

---

## 【コラム2】特定領域の深掘り＆プロジェクトアイデア

### CAN-FD スプリット終端・ビットタイミング設計と応用アイデア

MCX W70 / KW43 が備える **CAN-FD** は調停 500 kbps とデータ 2〜5 Mbps を切り替えるため物理層品質（TI SLOA101B）が重要です。両端の $120\,\Omega$ 終端を **$60\,\Omega$（1% 精度）×2＋中点 $4.7\,\text{nF}$** のスプリット終端にすると、差動 $120\,\Omega$ を保ったままコモンモード（$R_{\text{cm}} = 30\,\Omega$）に低域フィルタを形成できます。

$$
f_{c,\text{cm}} = \frac{1}{2\pi R_{\text{cm}} C_{\text{split}}} = \frac{1}{2\pi \times 30\,\Omega \times 4.7\,\text{nF}} \approx 1.13\,\text{MHz}
$$

高周波の同相ノイズを GND へ逃がし EMI を抑えます。2〜5 Mbps 時の波形鈍りを防ぐため ESD 保護には低容量 CAN 専用 TVS（$C_j \le 15\text{--}30\,\text{pF}$）を選びます。40 MHz クロック時の設定検証例を示します。

```c
#include <stdint.h>
#include <stdbool.h>
typedef struct { uint16_t brp; uint8_t tseg1, tseg2, sjw; } canfd_t;
// 40MHz: 500kbps(80TQ,80%), 2Mbps(20TQ,75%)
static const canfd_t k_nom = {1, 63, 16, 16}, k_dat = {1, 14, 5, 5};
bool canfd_ok(uint32_t clk, canfd_t t, uint32_t bps) {
    return t.brp && t.sjw <= t.tseg2 && (clk / (t.brp * (1U + t.tseg1 + t.tseg2)) == bps);
}
```

#### 応用アイデア：AMR 近接セーフティノード
作業者タグと台車側 MCX W70 / KW43 間で Channel Sounding 測距を常時実行し、2.0 m 以内で減速・0.8 m 以内で安全停止や保守ロック解除をスプリット終端付き CAN-FD で主制御部へ送信します。4 層基板 1 枚で 2.4 GHz CPWG・単一 GND ゾーニング・差動 $120\,\Omega$ CAN-FD 配線を統合する実践題材です。

---

## 参考文献・使用ソース

- [NXP MCX W70 and KW43 Wireless MCUs Add Bluetooth Channel Sounding — Electronics-Lab](https://www.electronics-lab.com/news/nxp-mcx-w70-and-kw43-wireless-mcus-add-bluetooth-channel-sounding/)
- [Advancing Secure Proximity and Localization with MCX W70 and KW43 — NXP](https://www.nxp.com/company/about-nxp/smarter-world-blog/BL-ADVANCING-SECURE-MCX-W70-KW43)
- [MCX W7x Fact Sheet (MCXW7XFS.pdf) — NXP](https://www.nxp.com/docs/en/fact-sheet/MCXW7XFS.pdf)
- [KW43-LOC Board Documentation — NXP MCUXpresso SDK](https://mcuxpresso.nxp.com/mcuxsdk/latest/boards/Wireless/kw43loc/index.html)
- [nRF54L15 Key Features — Nordic Semiconductor](https://docs.nordicsemi.com/r/bundle/ps_nrf54l15/page/keyfeatures_html5.html)
- [PCB Design Guidelines For Reduced EMI (SZZA009) — TI](https://www.ti.com/lit/an/szza009/szza009.pdf)
- [Introduction to the Controller Area Network (SLOA101B) — TI](https://www.ti.com/lit/an/sloa101b/sloa101b.pdf)
