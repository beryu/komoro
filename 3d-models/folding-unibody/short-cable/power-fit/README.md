# 折りたたみC案の昇圧部品と配線の収まり

内部電源を組み込む場合は、[配線の逃げとM2ねじ留め押さえを追加した差し替え4部品](retained/README.md)を参照。

PR #91のC案に内部給電の部品を組み込んだときの記録。トラックボールカバー、手前・奥の電源ふた、電池カバーを外した状態で撮影した。2枚目では電池とホルダーも外し、トレーの前後2か所を表示用に断面化した。

![右トレーに載せた昇圧部品](assembly-cover-off.png)

![電池ホルダー下の配線と干渉](routing-cover-off.png)

正式モデルの部品と配線は[Blender](retained/power-assembly.blend)と[FreeCAD](retained/power-assembly.FCStd)で確認できる。下記の干渉は改良前の組み合わせに対する結果。

## 収納結果

- 昇圧基板、PTC、ダイオード、ENスイッチ、嵌合済みコネクタ、加工後の仮定形状の電池ホルダーと単4電池は、現行トレーと、ふたを戻した位置のCADに体積干渉がなかった。
- 被覆外径0.86 mmの5本を並べた場合、電池下の溝の直線部では床との隙間が0.10 mm、ホルダー底面との隙間が0.09 mm、線同士の隙間が0.19 mm。これは公称寸法での値。
- **配線を含めた収まりは未成立。** 前後の電源室から溝へ下りる両端で、配線がトレーの床に当たる（ピンク）。電池の両端と奥の溝出口には、電池カバーを戻すと線に当たる箇所もある（紫）。

[干渉結果と座標](fit.json)は、直径を持つ配線ソリッドと現行CADを突き合わせた結果。体積0.001 mm³以下は集計外。はんだ盛り、熱収縮、両面テープの施工差、線材の許容曲げ半径、挿抜時の工具や指のスペースは未確認。電池端子の出方・ホルダー加工後の形状・PicoBladeの嵌合形状は仮定を含む。端子際には中心線半径0.35 mmの仮の曲がりがあり、製作時は線材に合わせて曲げを取り直す。配線経路は干渉の解消を確認してから製作寸法へ落とし込む。

## 配線の取り回し

| 接続 | 取り回し |
|---|---|
| BT1＋ → F1 → D1 → U1の6番I | 電池の奥端からF1へつなぎ、D1の帯のない側へ。帯側の橙線を電池下の溝に通し、手前のU1へ戻す |
| BT1− → U1の5番G | 電池の手前端から手前室へ。U1に入る手前でスイッチ用の戻り線とJ1入力側のGNDを分岐し、接合部を絶縁する |
| U1の2番EN → SW1中央、SW1のOFF側 → U1のGND | 水色のENと濃紺のGNDを電池下に並べて奥のスイッチへ。U1の1番Gと5番Gはモジュール内部で共通。U1の3番IとSW1のON側は未接続 |
| U1の4番O・5番G → J1 → 右XIAOの5V・GND | 桃色の5Vと濃紺のGNDを手前室の2極コネクタで着脱。コネクタのXIAO側2本を電池下へ通し、奥から右上板裏の既存溝へ渡す |

電池下の5本は5V・出力GND・D1からの入力・EN・スイッチGND。出力側GNDもJ1経由とし、外部USBを挿す前にJ1で5VとGNDを物理的に切り離す。端子番号はU1裏面の印字と照合する。[秋月のU1説明書](https://akizukidenshi.com/goodsaffix/AE-XCL103_20220802_web.pdf) · [Seeedのピン表](https://wiki.seeedstudio.com/XIAO_BLE/)

U1は10×7.5 mmの基板、F1はMF-R050の上限、D1はφ2.6×3.5 mm、SW1はSS12D01G4、J1は型番候補の2極PicoBladeを寸法の基準にした。F1とD1のリードは組立案に合わせて切断・成形した状態で描いた。 [F1寸法図](https://akizukidenshi.com/goodsaffix/mfr.pdf) · [D1寸法図](https://akizukidenshi.com/goodsaffix/1S4.pdf) · [SW1寸法図](https://akizukidenshi.com/goodsaffix/SS12D01G4-G_2.pdf) · [J1プラグ](https://www.molex.com/en-us/products/part-detail/510470200) · [J1レセプタクル](https://www.molex.com/en-us/products/part-detail/510210200)

## 再生成

改良前の比較画像を再生成する場合は、当時の版のスクリプトを使い、PR #91の組立CADを環境変数 POWER_FIT_SOURCE で指定する。リポジトリ直下からFreeCADとBlenderで実行する。

```sh
export POWER_FIT_OUTPUT="$(mktemp -d)"
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd -c \
  "import runpy; runpy.run_path('3d-models/folding-unibody/short-cable/power-fit/model.py', run_name='__main__')"
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
  --python 3d-models/folding-unibody/short-cable/power-fit/render.py
```
