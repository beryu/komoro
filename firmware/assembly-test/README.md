# komoro 組立テスト用ファームウェア

右側に XIAO nRF52840 Plus を1台搭載する基板用です。USB HID でキーボードとマウスを出力します。Bluetooth と ZMK Studio は無効です。

1. 電源を外し、XIAO のはんだブリッジや電源と GND の短絡がないことを確認します。
2. データ通信対応の USB ケーブルで Mac に接続し、XIAO のリセットボタンを素早く2回押します。表示されたドライブに [komoro-usb-test.uf2](komoro-usb-test.uf2) をコピーし、自動再起動を待ちます。
3. Mac の入力ソースを ABC にし、Caps Lock を解除してテキストエディットを開きます。ダイオード実装済みの右基板だけで始められます。基板裏面で、同じ Choc ソケット用の長方形パッド2枚だけを金属ピンセットで一瞬つなぎ、1キーずつ離します。
4. 左基板や PAW3222 を取り付ける際は先に USB を抜きます。接続後に再給電し、左側の入力と、ボールを上下左右に転がしたときのポインター移動を確認します。クリック、スクロール、レイヤー操作は割り当てていません。
5. 検査後は手順2と同じ方法で通常版の `kb_1.uf2` を書き戻します。

## 打鍵面から見た配列

裏面を上にして作業するときは左右の向きに注意してください。空白はキー間の区切りです。

```text
左側 (US)           右側
1 2 3 4 5 6           a b c d e f
7 8 9 0 w x           g h i j k l
y z - , . / ;         m n o p q r
! # $ % ^ & *       s t       u v
```

JIS 配列では左最下段が `! # $ % & ' (` になります。左最下段には Shift 付きの数字キーを使用しています。

## 再ビルド

[専用ファームウェア](https://github.com/beryu/zmk-keyboard-kb-1/tree/1e0c7c29095c4586d0d5990fc9914b72b4c16183) の作業用コピーで、`config/keymap.keymap` と `boards/shields/kb_1/kb_1.conf` をこのディレクトリの同名ファイルで置き換えます。ZMK v0.3 と config/west.yml 指定の PAW3222 ドライバーを用意した west ワークスペースで、次のようにビルドします。

```sh
# FW は作業用コピーの絶対パス
west build -p always -d build-komoro-test -b seeeduino_xiao_ble -s zmk/app \
  -S input-trackball -S input-listener -- -DSHIELD=kb_1 \
  -DZMK_CONFIG="$FW/config" -DZMK_EXTRA_MODULES="$FW"
```
