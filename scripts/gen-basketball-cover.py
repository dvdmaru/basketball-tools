#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen-basketball-cover.py — 籃球數據誌 特刊封面生成器（basketball.twtools.cc）
HTML template → Chrome headless → 2400×1260 PNG（純文字、IP 安全：無 logo/球員照/隊徽/聯盟標誌）。
品牌：炭黑 #14100e + 暖白 #f3ece4 + 籃球橘 #ef7d3a + 木地板金 #d9a04c（裝飾條/dot）。
與 baseball（navy/金）、foootball（森林綠）區隔。封面寫進 articles/<slug>/cover.png。

用法：python3 gen-basketball-cover.py            # 生成 COVERS 內全部
      python3 gen-basketball-cover.py <slug>...  # 只生成指定 slug（避免重生成全部造成無關 diff）
      python3 gen-basketball-cover.py --check [slug...]  # 只量版面、不寫 PNG（主標 ≤2 行、副標單行、副標不壓網址）
      python3 gen-basketball-cover.py --self-test        # 量測器的陽性＋陰性對照
生成時每張都會先量版面，違規會列出並以 exit 1 結束（PNG 仍照寫）。
⚠️ 這只擋「折行與重疊」；文字有沒有錨定文章見 check-cover-claims.py，**兩者都綠仍要逐張看 PNG**。
"""
import json, os, re, subprocess, sys, tempfile

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]


def chrome():
    for c in CHROME_CANDIDATES:
        if os.path.exists(c):
            return c
    raise SystemExit("Chrome not found")


# (article_slug, kicker, title_html, subtitle) — 新文章加封面：在這裡加一列再跑本腳本
COVERS = [
    ("nba-expansion-history", "NBA · 擴編史", "NBA 擴編史<br>加盟金對照", "西雅圖與拉斯維加斯的兩筆帳"),
    ("tpbl-local-scoring-record", "TPBL · 例行賽", "阿巴西 37 分<br>本土單場得分紀錄", "林書豪、林書緯的 36 分怎麼來？"),
    ("nba-cup-champions", "NBA · 季中錦標賽", "NBA 盃歷屆冠軍<br>比分與 MVP 對照", "2023–2026 · 從湖人到塞爾提克"),
    ("nba-gambling-cases", "NBA · 案件對照", "比斯利認罪<br>NBA 涉賭案對照", "法院進度與聯盟處分"),
    ("tpbl-team-scoring-record", "TPBL · 例行賽", "海神單場 143 分<br>TPBL 得分紀錄", "123 → 128 → 133 → 143"),
    ("nba-doncic-15000-points-4000-rebounds-4000-assists", "NBA · 生涯數據", "唐西奇第 513 場<br>三項門檻全達標", "15,000 分 · 4,000 籃板 · 4,000 助攻"),
    ("nba-kings-two-wins-first-18", "NBA · 例行賽歷史", "國王開季<br>2 勝 16 敗", "前 18 場至多兩勝 · 38 個已完賽隊季"),
    ("nba-cup-defending-champions-group-stage", "NBA · 季中錦標賽", "NBA 盃衛冕軍<br>連三屆小組出局", "2024 湖人 · 2025 公鹿 · 2026 尼克"),
    ("nba-oldest-triple-double-2026", "NBA · 年齡紀錄", "詹姆斯 41 歲 330 天<br>最年長大三元", "例行賽年齡榜 · 馬龍與鄧肯的歷史對照"),
    ("nba-wembanyama-50-points-5-blocks-5-threes", "NBA · 單場數據", "溫班亞馬 50 分<br>5 阻攻 5 三分", "三場至少 50 分 · 得分與阻攻歷史對照"),
    ("nba-35-point-scoring-seasons-doncic", "NBA · 2026–27 開季", "唐西奇前 15 場<br>場均 37.2 分", "截至 2026 年 11 月 22 日 · 歷史 35 分球季對照"),
    ("nba-jazz-bucks-1-13-start", "NBA · 2026–27 開季", "爵士、公鹿<br>同為 1 勝 13 敗", "前 14 場 × 四個歷史案例"),
    ("nba-flopping-penalty-basics", "NBA · 假摔罰則",
     "2012 罰款階梯<br>現行技術犯規＋1 罰球",
     "場上技術犯規＋1 罰球　·　漏吹後可賽後處理"),
    ('jokic-triple-double-record-chase', 'NBA · 約基奇大三元', '例行賽仍排第二<br>加計季後賽已領先', '例行賽 199 對 209 次\u3000·\u3000檢查日 2026-10-26'),
    ('clippers-kawhi-leonard-circumvention-penalties', 'NBA · 規避薪資上限案', '6 天內 3 封信<br>都說對方先開口', '球團罰款 3,000 萬美元\u3000·\u30002026 年 9 月'),
    ('stephen-curry-over-38-rule-extension', 'NBA · 38 歲條款', '38 歲條款<br>先看總共幾季', '合約總季數\u3000·\u3000年齡\u3000·\u3000適用例外'),
    ('nba-league-guide', 'NBA · 聯盟與賽制', '第 7 名<br>還要打附加賽', '東西區各 15 隊\u3000·\u3000前 6 名直接晉級'),
    ("taiwan-hoops-two-leagues", "台灣職籃 · 並立格局",
     "為什麼有<br>兩個聯盟",
     "TPBL 7 隊 × PLG 4 隊　·　賽程與制度分開看"),
    ("heping-basketball-gymnasium-guide", "台灣職籃 · 和平籃球館", "停車到 23 時<br>晚場先牽車", "190 個汽車位　·　捷運步行約 10 到 12 分鐘"),
    ("tpbl-playoffs-format-2026-27", "TPBL · 2026-27 季後賽", "寫三戰兩勝<br>最多只打兩場", "前三名直接進四強　·　第四、五名打挑戰賽"),
    ("fiba-world-cup-2027-asian-qualifiers-taiwan", "國際賽 · 世界盃資格賽", "兩度擊敗韓國<br>仍排第四", "中華隊 2 勝 4 敗　·　亞洲剩 3 席"),
    ("basketball-court-dimensions", "籃球規則 · 球場尺寸", "罰球線幾公尺<br>看從哪裡量", "從底線量 5.80　·　從籃板量 4.60"),
    ("uba-beginner-guide", "大專籃球 · UBA 入門", "四個組別<br>兩個級別", "115 學年度　·　男一級 16 隊，女一級 11 隊"),
    ("hbl-finals-guide", "HBL · 115 學年度總決賽", "3 月 13、14 日<br>小巨蛋見", "男女各四隊　·　八強單循環取前四"),
    ("basketball-terms-english-chinese", "新手村 · 籃球術語英文", "同一個 PF<br>兩個意思", "位置欄是大前鋒　·　數據欄是個人犯規"),
    ("kbl-beginner-guide", "國際籃球 · 韓國職籃 KBL", "第四節<br>只能上一名洋將", "10 隊　·　每隊 54 場　·　前 6 名進季後賽"),
    ("nbl-australia-beginner-guide", "國際籃球 · 澳洲職籃 NBL", "澳洲職籃<br>第 5 名要連贏 2 場", "10 隊　·　每隊 33 場　·　前 6 名有機會爭冠"),
    ("euroleague-beginner-guide", "國際籃球 · 歐洲籃球聯賽", "歐洲籃球聯賽<br>不是國家隊比賽", "20 隊　·　每隊 38 場　·　前 6 名直接進八強"),
    ("cba-beginner-guide", "國際籃球 · 中國職籃 CBA", "中國職籃<br>四位台灣球員", "20 隊　·　每隊 46 場　·　前 12 名進季後賽"),
    ("hbl-league-guide", "HBL · 115 學年度指南",
     "八強名單出爐<br>四強進小巨蛋",
     "115 學年度　·　1 月 12 日在板橋開打"),
    ("hbl-115-qualifier-schedule-guide", "HBL · 115 男生組資格賽",
     "男生組第一<br>仍要闖關",
     "男生組 27 隊爭 8 席　·　女生組取 4 隊晉級"),
    ('nba-2025-26-season-review', '2025-26 · 賽季回顧', '尼克等了 53 年<br>東區第 3 種子封王', '總冠軍賽 4:1 擊敗馬刺\u3000·\u300030 隊終局排名'),
    ("nba-2026-offseason-moves", "2026 NBA · 休賽季異動",
     "異動怎麼<br>確認？",
     "30 隊清單 · 交易追蹤　·　官方公告怎麼看"),
    ('lebron-james-76ers-24th-season', 'NBA · 詹姆斯轉隊', '第 24 個賽季<br>詹姆斯加盟 76 人', '76 人正式宣布簽約\u3000·\u3000生涯長度與年齡分開看'),
    ("taiwan-asian-games-2026-basketball", "名古屋亞運 · 台灣男籃",
     "小組 2 勝 1 敗<br>八強止步日本",
     "名單有傷退遞補　·　賽後回顧"),
    ("tpbl-plg-rules-compared", "台灣職籃 · 規則逐條對照",
     "身分分 2 種<br>還是 4 種",
     "TPBL 對 PLG　·　分類 · 註冊 · 選秀 · 交易"),
    ('nba-2026-draft-results', '2026 · 選秀完整名單', '60 個順位<br>27 筆選後易主', '選人球隊\u3000·\u3000選後去向\u3000·\u3000兩輪完整名單'),
    ("taiwan-hoops-2026-offseason-moves", "台灣職籃 · 2026 休賽季",
     "選秀只是起點<br>開季名單才定案",
     "選秀 · 正式簽約 · 官方名單　·　截至 2026-10-30"),
    # ⚠️ 封面是最會被單獨看到的載體（og:image），而標題塞不下一串限定詞。
    # 這篇的硬規則是「每一句 125 億都要看得出估值口徑＋報導層」，所以主標把「報導寫的是」
    # 四個字留著——那是限定詞不是贅字，⛔ 不要為了版面好看拿掉。
    # KG 21 號：儀式在未來（美國時間 2027-02-28），副標一律未來式；
    # 「唯一」有四個限定，封面放不下就不放，只寫「第二件」這個已證的事實。
    ('russell-westbrook-retirement-career-stats', 'NBA · 生涯數據回顧', '209 次大三元<br>衛斯布魯克退休', '18 季\u3000·\u30001,301 場\u3000·\u30007 隊'),
    ('kevin-garnett-wolves-21-jersey-retirement', 'NBA · 灰狼退休球衣', '波士頓 5 號<br>明尼蘇達 21 號', '美國時間 2027 年 2 月 28 日\u3000·\u3000第 2 件退休球衣'),
    ('wolves-lynx-sale-stad', 'NBA／WNBA · 股東換位', '原少數股東<br>擬接下控制權', '45 億美元兩隊估值\u3000·\u30002026 年 8 月協議'),
    ('lakers-sale-iger-kushner', 'NBA · 湖人易主協議', '報導寫的是估值<br>買方實付多少？', '報導估值 125 億美元\u3000·\u30002026 年 8 月協議'),
    ('don-nelson-nellie-ball', 'NBA · Nellie Ball', '名人堂稱創新者<br>他說要先看球員', '1,335 場例行賽勝利\u3000·\u3000小球與組織前鋒'),
    ('nba-2026-27-opening-night-christmas-schedule', '2026-27 · 台北賽程', '聖誕大戰<br>台北 12 月 26 日', '5 場\u3000·\u3000美東 EST 加 13 小時'),
    ("violation-vs-foul", "NBA · 違例與犯規",
     "防守三秒<br>罰技術犯規",
     "違例章的規定 · 技術犯規的罰則　·　用三個問題判哨聲"),
    ("read-box-score", "NBA · 技術統計表", "12 投 2 中<br>為什麼有 6 分？", "FGM 2 · 3PM 0 · FTM 2　·　PTS 與 +/-"),
    ("true-shooting-basics", "NBA · 命中率", "命中率都是 40%<br>得分效率差很多", "FG% · eFG% · TS%　·　三分與罰球"),
    ('salary-cap-basics', 'NBA · 薪資帽', '帽線、稅線<br>還有 2 道 apron', '2026-27 官方金額\u3000·\u3000apron 限制特定操作'),
    ('draft-lottery-basics', 'NBA · 選秀樂透', '最差 3 隊<br>各少 1 顆球', '2027 至 2029 年\u3000·\u30003-2-1 制'),
    ("positions-basics", "NBA · 五個位置",
     "五個位置<br>是在分什麼？",
     "教學角色、資料標籤　·　看球員實際做了什麼"),
    ("coachs-challenge-basics", "NBA · 教練挑戰",
     "挑戰之前<br>先叫一次暫停",
     "只能挑三種判決　·　挑錯，暫停就沒了"),
    ("zone-vs-man-defense", "NBA · 區域聯防",
     "可以打區域<br>仍要看防守三秒",
     "位置、時間與盯防　·　防持球者有例外"),
    ("two-way-contract-basics", "NBA · 雙向合約",
     "50 場怎麼算？<br>先看登錄",
     "Active List 上限　·　再看轉正"),
    ('restricted-free-agency-basics', 'NBA · 限制性自由球員', '資格報價<br>報價單與配對', '一般資格報價路徑\u3000·\u3000送達時間決定期限'),
    ("offensive-rating-pace-basics", "NBA · 進攻效率與節奏", "每 100 回合<br>差了 10 分", "假設同樣拿 115 分　·　回合數 100 與 92"),
    ('read-standings-basics', 'NBA · 戰績表', '兩隊先比對戰<br>多隊先看分組冠軍', '勝率相同才比序\u3000·\u3000剩下的隊從頭重比'),
    ("hbl-format-basics", "HBL · 115 甲級賽制",
     "同樣是八強<br>階段名稱不同",
     "男生組準決賽　·　女生組複賽"),
    ("hbl-rules-vs-fiba", "HBL · 115 規則體系",
     "乙級前兩關<br>才打 8 分鐘",
     "縣市預賽、分區複賽　·　不是乙級全部"),
    ("hbl-player-eligibility-basics", "HBL · 115 球員資格",
     "轉學就要<br>禁賽 1 年？",
     "先看曾否報名　·　學籍門檻有例外"),
    ("hbl-to-college-pathway", "HBL · 升學資格",
     "得申請<br>不等於錄取",
     "甲級隊員得依辦法申請　·　錄取仍看名額與分發"),
    ("hbl-awards-basics", "HBL · 115 個人獎項",
     "甲級 6 項<br>球員頭銜",
     "乙級 4 項　·　兩級都另列最佳教練"),
    ("hbl-tier-a-vs-b", "HBL · 甲乙級賽制",
     "甲乙級<br>只能選一邊",
     "資格賽未晉級　·　當學年不能改報乙級"),
    ("tpbl-plg-stats-glossary-basics", "台灣職籃 · 進階數據",
     "先分清基本表<br>排行與進階入口",
     "TPBL · PLG　·　目前頁面資訊不足"),
    ('waiver-buyout-basics', 'NBA · 棄約與買斷', '買斷談好金額<br>還要走完棄約程序', '48 小時認領\u3000·\u3000季後賽期限'),
    ("technical-flagrant-fouls-basics", "NBA · 技術犯規與惡意犯規",
     "技術犯規看行為<br>惡意犯規看接觸",
     "一級二級差在「過度」兩字　·　二級直接驅逐"),
    ('trade-rules-basics', 'NBA · 交易規則', '選秀權<br>不計入球員薪資', '薪資對應\u3000·\u3000apron\u3000·\u3000再交易限制'),
    ("fast-break-basics", "NBA · 快攻戰術",
     "快攻一定要<br>人多打人少？",
     "先看防守來不來得及　·　速度與站位"),
    ("goaltending-basket-interference-basics", "NBA · 妨礙中籃與干擾球",
     "九款清單<br>沒有分開定義",
     "防守違規判得分　·　進攻違規判取消"),
    ("shot-clock-reset-basics", "NBA · 進攻時間重設",
     "24 秒、14 秒<br>還是原讀數？",
     "先看事件　·　再看球權與發球位置"),
    ("charge-vs-block-basics", "NBA · 阻擋犯規與帶球撞人",
     "防守者先站定<br>責任在進攻者",
     "4 呎半圓要三個條件同時成立　·　FIBA 半圓是另一套"),
    ("away-from-the-play-foul-basics", "NBA · 離球犯規",
     "離球犯規<br>有兩個入口",
     "整場任一時點　·　發球出手前"),
    ("max-contract-designated-veteran-basics", "NBA · 頂薪與指定老將",
     "頂薪怎麼算？<br>先看年資",
     "取較高者　·　新合約與延長約"),
    ("nba-draft-eligibility-basics", "NBA · 選秀資格",
     "滿 19 歲<br>就能選秀？",
     "七款路徑　·　早期報名與撤回"),
    ("usage-rate-pie-basics", "NBA · 使用率與 PIE", "使用率很高<br>就代表投得好？", "USG% 不含命中數　·　PIE 有加也有減"),
    ("hbl-standings-tiebreak-basics", "HBL · 循環賽名次",
     "同分先看<br>對戰勝負",
     "敗一場也拿 1 分　·　互有勝負才比得失分差"),
    ("hbl-roster-size-basics", "HBL · 115 報名與出賽",
     "報名 15 或 18 人<br>每場名單 12 人",
     "甲級上限 15 人　·　乙級上限 18 人"),
    ("hbl-tier-b-road-to-finals-basics", "HBL · 乙級晉級路線",
     "縣市預賽後<br>還有分區、全國",
     "兩段都先循環後淘汰　·　對戰以當屆公告為準"),
    ("hbl-staff-qualification-basics", "HBL · 115 甲級職員",
     "一人可以<br>兼三職",
     "甲級領隊、總教練、隨隊教師　·　資格仍須各自符合"),
    ("hbl-eligibility-check-basics", "HBL · 115 資格查驗",
     "第一場查過<br>下一場仍要帶",
     "各階段首場交大會審查　·　其餘場次攜帶備查"),
    ('traveling-gather-steps-basics', 'NBA · 走步與 gather', '先找 gather<br>再看步數與樞軸', '原地接球看樞軸\u3000·\u3000開始運球另有限制'),
    ("eight-second-backcourt-basics", "NBA · 八秒限時",
     "8 秒被中斷<br>兩邊寫法不同",
     "NBA 列出新的 8 秒　·　FIBA 列出剩餘時間延續"),
    ("timeouts-basics", "NBA · 暫停配額",
     "還剩幾個暫停<br>算的是不同的帳",
     "NBA 例行賽 7 次　·　FIBA 上半場 2 次、下半場 3 次"),
    ("assist-metrics-basics",
     "NBA · 助攻進階指標",
     "都在看助攻<br>比的東西一樣嗎？",
     "AST%、Assist Ratio、AST/TO　·　NBA 指標"),
    ('minimum-team-salary-basics', 'NBA · 球隊薪資下限', '沒達薪資下限<br>差額能省下嗎？', 'Minimum Team Salary\u3000·\u3000付款與稅款分配'),
    ('ten-day-contract-basics', 'NBA · 10 天約', '10 天約<br>可能不只 10 天？', '期限、次數與名額'),
    ("jump-ball-vs-alternating-possession-basics", "NBA · 跳球與交替擁有",
     "跳球與交替擁有<br>球權怎麼決定？",
     "跳球、發球與箭頭　·　NBA／FIBA 規則"),
    ("five-second-rules-basics", "NBA · 5 秒",
     "NBA 的 5 秒<br>不是一條規則",
     "發球與背框運球　·　罰球則是 10 秒"),
    ("ball-returned-to-backcourt-basics", "NBA · 回場違例",
     "回場違例<br>什麼時候才算？",
     "控球、觸球與例外　·　NBA／FIBA 規則"),
    ("offensive-three-seconds-basics", "NBA · 進攻三秒",
     "進攻三秒<br>何時開始計數？",
     "起算條件與通融　·　NBA／FIBA 規則"),
    ("turnover-rate-metrics-basics", "NBA · 失誤指標",
     "四個失誤指標<br>三種分母字樣",
     "只有 TO Ratio 附 Formula 欄　·　TOV% 沒有 Formula 欄"),
    ("disabled-player-exception-basics", "NBA · 傷病球員例外",
     "傷病球員例外<br>能補誰、花多少？",
     "簽約、交易與棄約認領　·　申請與使用期限"),
    ("tpbl-2026-27-schedule-guide", "台灣職籃 · 2026-27 賽程",
     "7 隊各打<br>36 場",
     "例行賽 126 場　·　主客各 18 場"),
    ("easl-2026-27-guide", "台灣職籃 · EASL 2026-27",
     "台灣三隊<br>分在不同小組",
     "12 隊、3 組　·　小組賽 36 場"),
    ("free-throw-violations-basics", "NBA · 罰球違例",
     "罰球違例<br>補罰還是記 1 分？",
     "站位、干擾與碰球　·　NBA／FIBA 規則"),
    ("substitution-rules-basics", "NBA · 換人",
     "換人不是哨響<br>就能直接上場",
     "先報到　·　等裁判招手　·　再看情境"),
    ("three-point-line-basics", "NBA · 三分線",
     "三分線<br>投進算幾分？",
     "腳位、區域與距離　·　NBA／FIBA 規則"),
    ("rookie-scale-contract-basics", "NBA · 新秀合約",
     "新秀合約<br>80% 與 120%",
     "2023 NBA CBA　·　下限與上限，量的是同一個數字嗎？"),
    ("rebound-percentage-metrics-basics",
     "NBA · 籃板指標",
     "籃板一樣多<br>百分比怎麼不同？",
     "REB%、Chance%、Adjusted　·　NBA 籃板指標"),
    ("too-many-players-basics", "NBA · 場上人數不對",
     "場上人數不對<br>比賽能取消重來嗎？",
     "六人以上的處理　·　NBA 規則"),
    ("captain-role-basics", "NBA · 隊長",
     "隊長何時能問裁判<br>暫停期間或球死時",
     "NBA 暫停期間　·　FIBA 球死且比賽時鐘停止"),
    ("point-three-seconds-rule-basics", "NBA · 0.3 秒規則",
     "剩 0.2 秒<br>還能得分嗎？",
     "NBA 2025-26 與 FIBA 2026　·　0.3 秒規則"),
    ("game-protest-basics", "NBA · 賽後抗議",
     "賽後抗議<br>先看適用規則",
     "NBA 2025-26　·　FIBA 2026"),
    ("moratorium-period-basics", "NBA · Moratorium Period",
     "能談什麼？<br>何時能簽？",
     "先分談判與簽約　·　台北時間"),
    ('likely-unlikely-bonus-basics', 'NBA · Likely／Unlikely Bonus', 'Likely Bonus<br>一定領得到？', 'Salary 分類\u3000·\u3000實際賺得另有計算'),
    ("contract-option-clauses-basics", "NBA · 合約選擇權",
     "球隊選擇權<br>球員選擇權",
     "2023 NBA CBA　·　選擇權年與基本薪酬保障"),
    ("dribble-ends-double-dribble-basics", "NBA · 運球與二次運球",
     "運球停下來後<br>還能再運嗎？",
     "NBA 2025-26 與 FIBA 2026　·　運球結束與二次運球"),
    ("act-of-shooting-basics", "NBA · 投籃動作",
     "投籃動作<br>從哪裡開始？",
     "NBA 2025-26 與 FIBA 2026　·　投籃動作"),
    ("end-of-period-ball-in-flight-basics", "NBA · 時間到時的球",
     "時間到之後<br>誰碰到了球？",
     "NBA 2025-26 與 FIBA 2026　·　飛行中的投籃"),
    ("ball-out-of-bounds-last-touch-basics", "NBA · 球出界",
     "球出界<br>算誰的？",
     "NBA 2025-26 與 FIBA 2026　·　最後觸球與恢復程序"),
    ("award-eligibility-65-games-basics", "NBA · 五項榮譽",
     "65 場門檻<br>怎麼算出賽？",
     "20 分鐘與兩場例外　·　62 場傷病路徑"),
    ("physical-exam-contract-validity-basics", "NBA · 體檢與合約",
     "體檢與合約<br>Exhibit 6",
     "2023 NBA CBA　·　體檢判定與合約有效性"),
    ("potential-assists-basics",
     "NBA · Potential Assists",
     "兩欄的差額<br>就是隊友投丟嗎？",
     "Potential Assists 與 AST　·　出手與投進的條件"),
    ("free-throw-attempt-rate-basics", "NBA · 罰球出手率", "罰球出手率一樣<br>罰球就一樣準嗎？", "球隊的 FTA / FGA　·　罰球命中率另看 FT%"),
    ("rim-defense-metrics-basics", "NBA · 籃下防守", "籃下 DFG%<br>25% 就防得更好嗎？", "先看哪一組出手　·　再看出手數"),
    ("drives-tracking-basics", "NBA · Drives", "切入很多<br>Drives 就很多嗎？", "半場運球攻框的計數條件"),
    ("screen-assists-basics", "NBA · Screen Assists", "擋出空檔<br>就記一次嗎？", "Screen Assists 的投籃命中條件"),
    ("contested-shots-basics", "NBA · Contested Shot / Shots", "只差一個 s<br>記的就不一樣", "距離、防守動作與對手命中率"),
    ("nba-cup-2026-format-guide", "NBA · 季中錦標賽",
     "四強改到高種子主場<br>冠軍戰搬到 Hinkle",
     "小組賽與晉級規則　·　和 2025 年相同"),
]

HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:1200px;height:630px;overflow:hidden}}
body{{
  font-family:"PingFang TC","Heiti TC","Noto Sans CJK TC",sans-serif;
  background:
    radial-gradient(1100px 720px at 80% -12%, rgba(239,125,58,.20), transparent 60%),
    linear-gradient(135deg,#241d19 0%,#14100e 52%,#0a0807 100%);
  color:#f3ece4;position:relative;
}}
.frame{{position:absolute;inset:28px;border:1.5px solid rgba(239,125,58,.40);border-radius:10px}}
.seam{{position:absolute;width:1500px;height:1500px;border:3px solid rgba(239,125,58,.18);
  border-radius:50%;right:-820px;top:-340px}}
.seam2{{position:absolute;width:1500px;height:1500px;border:3px solid rgba(239,125,58,.10);
  border-radius:50%;right:-760px;top:-280px}}
.pad{{position:absolute;inset:0;padding:74px 78px 128px;display:flex;flex-direction:column;height:100%}}
.top{{display:flex;align-items:center;gap:18px}}
.mark{{font-family:"Arial Black","PingFang TC",sans-serif;font-weight:900;letter-spacing:1px;
  font-size:30px;color:#ef7d3a}}
.dot{{width:7px;height:7px;border-radius:50%;background:#d9a04c;opacity:.9}}
.mk-tag{{font-size:18px;color:rgba(243,236,228,.62);letter-spacing:2px;font-weight:600}}
.kicker{{margin-top:auto;display:inline-block;align-self:flex-start;
  background:rgba(239,125,58,.16);border:1px solid rgba(239,125,58,.52);
  color:#ef7d3a;font-size:24px;font-weight:700;letter-spacing:3px;
  padding:9px 22px;border-radius:999px}}
h1{{font-size:104px;line-height:1.08;font-weight:900;margin:26px 0 0;
  letter-spacing:1px;color:#fff;text-shadow:0 2px 30px rgba(0,0,0,.40)}}
.bar{{width:96px;height:5px;background:linear-gradient(90deg,#ef7d3a,#d9a04c);
  border-radius:4px;margin:30px 0 22px}}
.sub{{font-size:32px;font-weight:600;color:rgba(243,236,228,.84);letter-spacing:1px}}
.foot{{position:absolute;left:78px;bottom:60px;font-size:21px;letter-spacing:2px;
  color:rgba(239,125,58,.74);font-weight:600}}
</style></head><body>
<div class="seam"></div><div class="seam2"></div>
<div class="frame"></div>
<div class="pad">
  <div class="top"><span class="mark">@BASKETBALL</span><span class="dot"></span>
    <span class="mk-tag">{mktag}</span></div>
  <div class="kicker">{kicker}</div>
  <h1>{title}</h1>
  <div class="bar"></div>
  <div class="sub">{sub}</div>
</div>
<div class="foot">basketball.twtools.cc</div>
<script>
(function(){{
  // 版面量測（不影響畫面）：結果寫進 #layout-metrics，由 gen-basketball-cover.py 的 measure() 讀。
  function oneLine(el){{var p=document.createElement(el.tagName);p.className=el.className;
    p.style.cssText="position:absolute;visibility:hidden;white-space:nowrap";p.textContent="字";
    document.body.appendChild(p);var h=p.getBoundingClientRect().height;p.remove();return h;}}
  var h1=document.querySelector("h1"), sub=document.querySelector(".sub"),
      foot=document.querySelector(".foot"), frame=document.querySelector(".frame");
  var m={{h1Lines:Math.round(h1.getBoundingClientRect().height/oneLine(h1)),
         subLines:Math.round(sub.getBoundingClientRect().height/oneLine(sub)),
         subBottom:Math.round(sub.getBoundingClientRect().bottom),
         footTop:Math.round(foot.getBoundingClientRect().top),
         frameBottom:Math.round(frame.getBoundingClientRect().bottom)}};
  var o=document.createElement("script");o.type="application/json";o.id="layout-metrics";
  o.textContent=JSON.stringify(m);document.body.appendChild(o);
}})();
</script>
</body></html>"""

# 版面規格（2026-10-10 兩批共 12 張封面、首版 7 張溢版後量到的）：主標固定兩行、副標單行、副標不壓到網址。
# 中文主標約 9 字／行不折、10 字折；副標含兩段英文會折。check-cover-claims.py 只驗文字錨定、不驗版面，所以由這裡把關。
MAX_H1_LINES = 2
MAX_SUB_LINES = 1


def measure(html):
    """用 headless Chrome 渲染 html 並回傳版面量測（dict）。"""
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
        f.write(html); tmp = f.name
    try:
        r = subprocess.run(
            [chrome(), "--headless", "--disable-gpu", "--hide-scrollbars", "--window-size=1200,630",
             "--virtual-time-budget=2000", "--dump-dom", f"file://{tmp}"],
            check=True, capture_output=True, text=True)
    finally:
        os.unlink(tmp)
    # 要匹配「生成出來的」標籤（type 在前、id 在後、內容是 JSON 物件），不能只認 id 字串：
    # 量測腳本的原始碼自己就含 id="layout-metrics" 這串字。
    m = re.search(r'<script type="application/json" id="layout-metrics">(\{.*?\})</script>', r.stdout, re.S)
    if not m:
        raise SystemExit("量測失敗：DOM 裡找不到 #layout-metrics（Chrome 沒執行量測腳本？）")
    return json.loads(m.group(1))


def violations(m):
    out = []
    if m["h1Lines"] > MAX_H1_LINES:
        out.append(f"主標 {m['h1Lines']} 行（上限 {MAX_H1_LINES}；中文約 9 字／行）")
    if m["subLines"] > MAX_SUB_LINES:
        out.append(f"副標 {m['subLines']} 行（上限 {MAX_SUB_LINES}；含兩段英文易折，縮短或拿掉年份與條號）")
    if m["subBottom"] > m["footTop"] - 6:
        out.append(f"副標底 {m['subBottom']}px 壓到網址列（網址頂 {m['footTop']}px）")
    if m["subBottom"] > m["frameBottom"]:
        out.append(f"副標底 {m['subBottom']}px 超出外框（{m['frameBottom']}px）")
    return out


def self_test():
    """陽性＋陰性對照：一張刻意溢版的、一張正常的，都要被量測正確分類，否則檢查本身不可信。"""
    ok = HTML.format(kicker="NBA · 測試", title="禁止第二次運球<br>自願結束或已經結束",
                     sub="NBA voluntarily ended　·　FIBA first dribble has ended", mktag="NBA 特刊 · 數據深度")
    bad_title = HTML.format(kicker="NBA · 測試", title="球出界算誰的<br>首句都看最後碰球的人",
                            sub="句尾 NBA 接 provided　·　FIBA 接 even if", mktag="NBA 特刊 · 數據深度")
    bad_sub = HTML.format(kicker="NBA · 測試", title="禁止第二次運球<br>自願結束或已經結束",
                          sub="NBA 2025-26 voluntarily ended　·　FIBA 2026 first dribble has ended", mktag="NBA 特刊 · 數據深度")
    results = {name: violations(measure(h)) for name, h in (("正常", ok), ("主標 10 字", bad_title), ("副標過長", bad_sub))}
    for name, v in results.items():
        print(f"  {name}: {'通過' if not v else '違規 → ' + '；'.join(v)}")
    # 注意：「正常」那張在不同字型環境下副標寬度可能不同；失敗時先看量測值再判斷是檢查壞了還是環境不同。
    if results["正常"] or not results["主標 10 字"] or not results["副標過長"]:
        raise SystemExit("self-test 失敗：檢查器對陽性／陰性對照的判定不符預期")
    print("self-test 通過（正常張通過、兩張溢版張都被抓到）")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    league_tag = {"nba": "NBA", "tpbl": "TPBL", "plg": "PLG", "hbl": "HBL",
                  "taiwan": "台灣籃球", "easl": "EASL",
                  "heping": "台灣籃球", "uba": "UBA", "fiba": "國際籃球", "basketball": "籃球",
                  "kbl": "國際籃球", "nbl": "國際籃球", "euroleague": "國際籃球", "cba": "國際籃球"}
    args = sys.argv[1:]
    if "--self-test" in args:
        return self_test()
    check_only = "--check" in args
    only = {a for a in args if not a.startswith("--")}
    unknown = only - {slug for slug, *_ in COVERS}
    if unknown:
        raise SystemExit(f"未知 slug（不在 COVERS 內）：{', '.join(sorted(unknown))}")
    failed = []
    for slug, kicker, title, sub in COVERS:
        if only and slug not in only:
            continue
        lg = slug.split("-", 1)[0]
        mktag = f"{league_tag.get(lg, 'NBA')} 特刊 · 數據深度"
        html = HTML.format(kicker=kicker, title=title, sub=sub, mktag=mktag)
        v = violations(measure(html))
        if v:
            failed.append(slug)
            print(f"❌ {slug}：" + "；".join(v))
        elif check_only:
            print(f"✓ {slug}（版面量測通過）")
        if check_only:
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
            f.write(html); tmp = f.name
        art_dir = os.path.join(root, "articles", slug)
        os.makedirs(art_dir, exist_ok=True)
        out = os.path.join(art_dir, "cover.png")
        subprocess.run(
            [chrome(), "--headless", "--disable-gpu", "--hide-scrollbars",
             "--force-device-scale-factor=2", "--window-size=1200,630",
             "--default-background-color=00000000",
             f"--screenshot={out}", f"file://{tmp}"],
            check=True, capture_output=True)
        os.unlink(tmp)
        print(f"✓ {out}")
    if failed:
        raise SystemExit(f"版面量測未過 {len(failed)} 張：{', '.join(failed)}（PNG 已照寫，修文案後重生；仍要逐張目視）")


if __name__ == "__main__":
    main()
