# README

OESK OS / AUTOSAR OS 環境で実行されたタスクやタスク内の関数の実行時間を解析するためのツールです。
テキストデータで記録されたデータを解析し、処理の内訳を表示します。

テキストデータはコンソール表示されるデータです。別途テキストデータに保存してツールに渡されます。
ツールにはファイルパスを引数で渡します。

ログは以下の形式で記録されます。入力は時系列順前提で記録されます。

[pc_time] cputime DEBUG@ts,event,id,arg

例)
[2026-07-29T15:38:37.879+09:00] 234 DEBUG@23f,1,0,0
[2026-07-29T15:38:37.879+09:00] 16858 DEBUG@40f0,2,0,432f

pc_timeはログを取得したPCの時間です。
cputimeはCPUのカウンタ値です。
DEBUGはデバッグレベルです。
tsは計測対象内でのカウンタタイマーの時間です。HEXで表記され、0.0000125ms = 12.5nsの単位で加算されます。
eventは計測対象内でのイベントのIDです。HEXで表記されます。Event IDと照合するときは、DECに変換してください。
idはイベントごとにそれぞれ持つ番号です。HEXで表記されます。IDと照合するときは、DECに変換してください。
argはイベントごとの任意データです。HEXで表記されます。

処理時間の算出には、tsを使ってください。計測対象内のバッファに格納されたデータをコンソールに出力しているため、
pc_timeやcputimeは処理時間の内訳には利用できません。

以下の表はeventを示す表です。

| event id | event                |
| -------- | -------------------- |
| 1        | TRACE_TASK_BEGIN     |
| 2        | TRACE_TASK_END       |
| 5        | TRACE_NG             |
| 6        | TASK_A_FUNCTION      |
| 7        | TASK_B_FUNCTION      |
| 100      | PRE_TASK_HOOK        |
| 101      | POST_TASK_HOOK       |



TRACE_TASK_BEGINはid,argは0固定です。
TRACE_TASK_ENDはidは0固定で、argにTRACE_TASK_BEGINからの時間の差が入ります。
TRACE_NGはidは0固定で、argにTRACE_TASK_BEGINからの時間の差が入ります。
TRACE_NGは計測終了を表すため、必ず出力されます。そのため、特にこのイベントで特別な処理は必要ありません。TRACE_NGがあっても集計をします。

TASK_A_FUNCTIONとTASK_B_FUNCTIONは Task A と Task B タスク内の関数実行の開始と終了をトレースするためのイベントですが、表現方法が違います。

TASK_A_FUNCTIONは、OESK OS / AUTOSAR OS 環境で実行されたタスクの一つのAタスクで実行される関数と関数の間に挿入されたトレース用イベントを示します。このイベントのIDは以下の表で示した組み合わせで実行中の関数がわかるようになっています。
以下の表では、TASK_A_FUNCTIONイベントのID = 1 のイベントから ID = 2 のイベントまでの間に BswM 関数が実行されている、という見方です。
表に書かれていない、ID = 3, ID = 4 の間はAタスクのイベントにない関数が実行されています。

| id A | id B | FUNCTION             |
| ---- | ---- | -------------------- |
| 1    | 2    | BswM                 |
| 2    | 3    | EcuM                 |
| 4    | 5    | Fee                  |
| 5    | 6    | vMemAc               |


TASK_B_FUNCTIONは、OESK OS / AUTOSAR OS 環境で実行されたタスクの一つのBタスクで実行される関数と関数の間に挿入されたトレース用イベントを示します。このイベントの arg には、 0 = 開始、 1 = 終了を表します。

| id | event                |
| -- | -------------------- |
| 1  | SOUND                |
| 2  | SW_INPUT             |
| 3  | SYSTEM               |
| 4  | PORT                 |

PRE_TASK_HOOKとPOST_TASK_HOOKはOSで定義されたHook関数が実行されたタイミングを示します。
このとき、idは、OESK OS / AUTOSAR OS 環境で定義されたタスクIDを示します。

| id | event       |
| -- | ----------- |
| 1  | POWER       |
| 2  | TASK A      |
| 3  | DISPLAY     |
| 4  | 1MS         |
| 5  | TASK B      |

このツールでは、TRACE_TASK_BEGIN から TRACE_TASK_END を一つの計測区間とし、その区間の処理のイベントごとの ts の差から処理時間の内訳を算出し、分析結果として表示します。

OSの優先度に従い、実行中のタスクから PRE_TASK_HOOK と POST_TASK_HOOKのタイミングで実行されるタスクが切り替わります。そのため、処理の内訳を計算する際にはプリエンプティブされることを考慮した数値にする必要があります。
考慮するのは、TASK Bで ID=1が実行中にTASK Aが割り込んだ場合は、TASK Bが終了のイベントを出さずにTASK Aに切り替わります。TASK BのPOST_TASK_HOOKイベントは出ますが、そのタイミングでは、TASK BのID=1の処理が一度終わり、PRE_TASK_HOOKで再度TASK Bに処理が戻ってきたときに、TASK B ID=1の処理を再開します。このとき、イベントの順番としては、POST_TASK_HOOK id=X でタスクXが中断し、次の PRE_TASK_HOOK id=Y でタスクYが開始/再開となります。TRACE_TASK_BEGIN 開始時点では、原則 TASK B が開始されています。そのため、POST_TASK_HOOK の id = 5 (TASK B) が最初の切り替わりになります。

TASK_A_FUNCTION の ID = 3, ID = 4 のように表にない区間の場合は、 TASK Aの処理時間として計上します。


ツールの出力形式はCSVです。
カレントディレクトリに固定名で出力します。

まずはログを単純に可読性を上げた report.csv ファイルとして出力します。
```csv
section_index,lnum,ts,time,event_raw,event_id,event_name,id,id_name,arg,diff_value
1,1,23f,0.007188,1,1,TRACE_TASK_BEGIN,0,,0,0
1,2,432,0.013425,65,100,POST_TASK_HOOK,5,TASK B,0,0.006237
1,3,645,0.020063,64,101,PRE_TASK_HOOK,2,TASK A,0,0.006638
```

section_index: 何番目の TRACE_TASK_BEGIN からの計測区間か
lnum: テキストデータの何行目か
ts: テキストデータのtsセクションの値
time: tsをDecに変換して、0.0000125ms と乗算した値
event_id: テキストデータのeventセクションの値
event_name: event_idを引き当てた名前
id: テキストデータの id セクションの値
id_name: event ごとの id を引き当てた名前
arg: テキストデータの arg セクションの値
diff_value: 前回イベントからの差分


更に、簡単に集計した結果を report_summary.csv として出力します。

```csv
section_index,item_type,item_name,count,total_ms,average_ms,ratio_percent
1,TASK_B_FUNCTION,SOUND,3,1.250000,0.416667,42.10
1,TASK_A_FUNCTION,BswM,1,0.320000,0.320000,10.78
1,TASK_A_OTHER,TASK_A_OTHER,1,0.080000,0.080000,2.69
```

section_index: 何番目の TRACE_TASK_BEGIN からの計測区間か
item_type: TASK_A_FUNCTION, TASK_B_FUNCTION, TASK_A_OTHER など
item_name: 関数名またはイベント名
count: 集計回数
total_ms: 合計時間
average_ms: 平均時間
ratio_percent: 計測区間全体に対する割合# Trace-cpu
