# 13~24: 두 번째 묶음. gen.py가 S에 덧붙인다.
# 13 parking
pill = ""
for x,lab,c in [(90,"B1","#D9875E"),(470,"B2","#1E9E6A"),(850,"B3","#2B2F3D")]:
    pill += f'<rect x="{x}" y="440" width="140" height="860" fill="#CFC5B3"/><rect x="{x}" y="520" width="140" height="130" fill="{c}"/>'+T(x+70,608,0,lab,64,800,"#FFFEFA")
S["13_parking"] = ("주차한 층이 기억 안 나요", f'''
{bubble(300,270,520,"내 차 몇 층이더라?")}{pill}
{T(540,850,0,"?",150,800,"#E2505A")}
<path d="M330 1020 L390 900 H690 L750 1020Z" fill="#2B2F3D"/>
<rect x="250" y="1010" width="580" height="230" rx="50" fill="#8DBDB3"/>
<rect x="280" y="1060" width="110" height="50" rx="16" fill="#E2505A"/><rect x="690" y="1060" width="110" height="50" rx="16" fill="#E2505A"/>
<rect x="410" y="1140" width="260" height="70" rx="12" fill="#FFFEFA"/>{T(540,1191,0,"12가 3456",44)}
<rect x="290" y="1240" width="90" height="60" rx="14" fill="#1D2130"/><rect x="700" y="1240" width="90" height="60" rx="14" fill="#1D2130"/>
''')
# 14 vending
cans=""
cols=["#D9875E","#8DBDB3","#F6C453","#1E9E6A"]
for r,sy in enumerate([560,780,1000]):
    for i in range(4):
        if r==1 and i==3: continue
        x=265+i*92
        cans+=f'<rect x="{x}" y="{sy-140}" width="70" height="140" rx="14" fill="{cols[(i+r)%4]}"/><rect x="{x}" y="{sy-112}" width="70" height="26" fill="#FFFEFA" opacity=".6"/>'
    cans+=f'<rect x="240" y="{sy}" width="400" height="14" fill="#B9A88C"/>'
S["14_vending"] = ("돈만 먹은 자판기", f'''
{sh(200,300,680,1000,40)}<rect x="200" y="300" width="680" height="1000" rx="40" fill="#2B2F3D"/>
<rect x="240" y="340" width="400" height="690" rx="16" fill="#EFE7D9"/>{cans}
<g transform="rotate(32 541 780)"><rect x="541" y="640" width="70" height="140" rx="14" fill="#1E9E6A"/><rect x="541" y="668" width="70" height="26" fill="#FFFEFA" opacity=".6"/></g>
<ellipse cx="620" cy="730" rx="105" ry="115" fill="none" stroke="#E2505A" stroke-width="9"/>
<rect x="680" y="380" width="170" height="90" rx="14" fill="#1D2130"/>{T(765,442,0,"0원",52,800,"#E2505A")}
<rect x="730" y="520" width="70" height="120" rx="14" fill="#1D2130"/><rect x="756" y="540" width="18" height="80" rx="9" fill="#8A8173"/>
<circle cx="725" cy="720" r="26" fill="#F6C453"/><circle cx="805" cy="720" r="26" fill="#F6C453"/><circle cx="725" cy="800" r="26" fill="#F6C453"/><circle cx="805" cy="800" r="26" fill="#F6C453"/>
<rect x="260" y="1100" width="360" height="110" rx="18" fill="#1D2130"/>
''')
# 15 OMR
rows=""
marks={1:2,2:4,4:1,5:3,6:2}
for n in range(1,7):
    y=470+(n-1)*130
    if n==3: rows+=f'<rect x="180" y="{y-56}" width="720" height="112" rx="16" fill="#FCEBC4"/>'
    rows+=T(240,y+17,0,str(n),48,800)
    for k in range(1,5):
        x=330+(k-1)*120
        if marks.get(n)==k: rows+=f'<ellipse cx="{x}" cy="{y}" rx="32" ry="42" fill="#1D2130"/>'
        else: rows+=f'<ellipse cx="{x}" cy="{y}" rx="32" ry="42" fill="none" stroke="#E2505A" stroke-width="5"/>'+T(x,y+14,0,str(k),40,700,"#E2505A")
S["15_omr"] = ("답을 한 칸씩 밀려 썼어요", f'''
{sh(160,300,760,990,24)}<rect x="160" y="300" width="760" height="990" rx="24" fill="#FFFEFA"/>
<path d="M160 324 Q160 300 184 300 H896 Q920 300 920 324 V400 H160Z" fill="#E2505A"/>{T(540,370,0,"답안지",52,800,"#FFFEFA")}
<line x1="290" y1="420" x2="290" y2="1250" stroke="#FBE9EA" stroke-width="6"/>{rows}
<path d="M830 740 C900 800 900 900 840 960 M830 870 C900 930 900 1030 840 1090 M830 1000 C900 1060 900 1160 840 1220" stroke="#E2505A" stroke-width="8" fill="none"/>
<path d="M840 960 l4 -40 M840 960 l38 -12 M840 1090 l4 -40 M840 1090 l38 -12 M840 1220 l4 -40 M840 1220 l38 -12" stroke="#E2505A" stroke-width="8"/>
''')
# 16 scale
S["16_scale"] = ("운동했는데 몸무게가 늘었어요", f'''
{bubble(440,280,500,"오늘 운동 2시간!")}
<g transform="rotate(-12 300 560)"><rect x="140" y="545" width="320" height="30" rx="15" fill="#8A8173"/>
<rect x="150" y="480" width="56" height="160" rx="16" fill="#2B2F3D"/><rect x="100" y="505" width="50" height="110" rx="14" fill="#2B2F3D"/>
<rect x="394" y="480" width="56" height="160" rx="16" fill="#2B2F3D"/><rect x="450" y="505" width="50" height="110" rx="14" fill="#2B2F3D"/></g>
<path d="M610 520 q-20 30 0 50 q20 20 0 50" stroke="#8DBDB3" stroke-width="10" fill="none"/>{drop(700,560,1.2)}{drop(760,660,0.9)}
{sh(200,800,680,480,80)}<rect x="200" y="800" width="680" height="480" rx="80" fill="#8DBDB3"/>
<rect x="350" y="860" width="380" height="160" rx="24" fill="#1D2130"/>{T(540,965,0,"+1.2kg",80,800,"#E2505A")}
<path d="M760 1000 v-110 m-30 30 l30 -30 l30 30" stroke="#E2505A" stroke-width="12" fill="none"/>
<rect x="290" y="1080" width="200" height="150" rx="60" fill="#EFE7D9"/><rect x="590" y="1080" width="200" height="150" rx="60" fill="#EFE7D9"/>
''')
# 17 receipt
items=[("파스타 2","32,000"),("피자 1","21,000"),("음료 3","12,000")]
it=""
for i,(a,b) in enumerate(items):
    y=520+i*90; it+=T(330,y,0,a,44,700,"#1D2130","start")+T(750,y,0,b,44,700,"#1D2130","end")
zz="".join(f'L{280+i*26+13} {1290 if i%2==0 else 1260} ' for i in range(20))
S["17_receipt"] = ("영수증에 숨어 있던 한 줄", f'''
<path d="M280 270 H800 V1270 {''.join(f'L{800-i*26-13} {1290 if i%2==0 else 1270} L{800-i*26-26} 1270 ' for i in range(20))} Z" fill="#FFFEFA"/>
{T(540,370,0,"영수증",60,800)}<path d="M320 420 H760" stroke="#B9A88C" stroke-width="5" stroke-dasharray="14 10"/>
{it}
<rect x="306" y="740" width="470" height="80" rx="14" fill="#F6C453" opacity=".65"/>{T(330,795,0,"봉사료 10%",44,800,"#E2505A","start")}{T(750,795,0,"6,500",44,800,"#E2505A","end")}
<path d="M320 880 H760" stroke="#B9A88C" stroke-width="5" stroke-dasharray="14 10"/>
{T(330,980,0,"합계",56,800,"#1D2130","start")}{T(750,980,0,"71,500",56,800,"#1D2130","end")}
<rect x="340" y="1060" width="400" height="110" rx="6" fill="none"/>
{"".join(f'<rect x="{350+i*20}" y="1060" width="{8 if i%3 else 12}" height="110" fill="#1D2130"/>' for i in range(19))}
<path d="M110 780 H250 m-40 -36 l40 36 l-40 36" stroke="#E2505A" stroke-width="14" fill="none"/>
''')
# 18 washer
shirt=lambda x,y,s,c: f'<path transform="translate({x} {y}) scale({s})" d="M-60 -60 L-20 -70 Q0 -55 20 -70 L60 -60 L85 -20 L55 -5 L50 70 H-50 L-55 -5 L-85 -20Z" fill="{c}"/>'
S["18_washer"] = ("빨간 양말 하나 때문에", f'''
{sh(210,330,660,970,40)}<rect x="210" y="330" width="660" height="970" rx="40" fill="#FFFEFA"/>
<path d="M210 370 Q210 330 250 330 H830 Q870 330 870 370 V480 H210Z" fill="#E6DED0"/>
<rect x="270" y="370" width="220" height="70" rx="12" fill="#1D2130"/>{T(380,422,0,"00:42",44,800,"#8DBDB3")}
<circle cx="760" cy="405" r="44" fill="#FFFEFA" stroke="#B9A88C" stroke-width="8"/><line x1="760" y1="405" x2="760" y2="370" stroke="#1D2130" stroke-width="8"/>
<circle cx="540" cy="860" r="270" fill="#CFC5B3"/><circle cx="540" cy="860" r="225" fill="#F3D2D2"/>
<clipPath id="g"><circle cx="540" cy="860" r="225"/></clipPath><g clip-path="url(#g)">
<path d="M315 900 q60 -30 120 0 t120 0 t120 0 t120 0 V1100 H315Z" fill="#E2505A" opacity=".18"/>
{shirt(450,800,1.25,"#F0A9AE")}{shirt(630,900,1.15,"#F5BFC3")}{shirt(470,980,1.0,"#F0A9AE")}
<path d="M640 720 V800 Q640 830 670 830 H710" stroke="#E2505A" stroke-width="46" fill="none" transform="rotate(15 670 780)"/><path d="M618 726 H662" stroke="#FFFEFA" stroke-width="10" transform="rotate(15 670 780)"/></g>
<circle cx="540" cy="860" r="225" fill="none" stroke="#B9A88C" stroke-width="14"/>
<circle cx="380" cy="740" r="14" fill="#FFFEFA" opacity=".8"/><circle cx="410" cy="700" r="9" fill="#FFFEFA" opacity=".8"/>
<circle cx="672" cy="768" r="88" fill="none" stroke="#E2505A" stroke-width="8" stroke-dasharray="18 12"/>
''')
# 19 departures
rowsd=""
for i,(t,d,st,hl) in enumerate([("09:10","도쿄","탑승 중",0),("09:25","오사카","정시",0),("09:40","제주","지연 3시간",1),("10:05","방콕","정시",0)]):
    y=520+i*115
    if hl: rowsd+=f'<rect x="110" y="{y-62}" width="860" height="94" rx="12" fill="#E2505A"/>'
    c="#FFFEFA" if hl else "#FCEBC4"
    rowsd+=T(140,y,0,t,48,800,c,"start")+T(340,y,0,d,48,800,c,"start")+T(940,y,0,st,48,800,"#FFFEFA" if hl else ("#8DBDB3" if i==0 else c),"end")
S["19_departures"] = ("출발 10분 전, 지연 3시간", f'''
{sh(90,290,900,740,30)}<rect x="90" y="290" width="900" height="740" rx="30" fill="#1D2130"/>
<path d="M140 370 l60 -14 l10 -30 l14 4 l-4 30 l40 -8 l8 10 l-40 22 l20 30 l-12 4 l-26 -26 l-56 6z" fill="#F6C453"/>{T(280,385,0,"출발",56,800,"#F6C453","start")}
<line x1="120" y1="420" x2="960" y2="420" stroke="#8A8173" stroke-width="4"/>{rowsd}
{sh(410,1060,260,230,30)}<rect x="480" y="1010" width="120" height="70" rx="20" fill="none" stroke="#8A8173" stroke-width="14"/>
<rect x="410" y="1060" width="260" height="220" rx="30" fill="#D9875E"/><path d="M480 1080 V1260 M600 1080 V1260" stroke="#FFFEFA" stroke-opacity=".5" stroke-width="10"/>
<circle cx="450" cy="1290" r="14" fill="#1D2130"/><circle cx="630" cy="1290" r="14" fill="#1D2130"/>
''')
# 20 alarm
al=""
for i,t in enumerate(["07:00","07:05","07:10","07:15"]):
    y=470+i*150
    al+=T(380,y,0,t,68,800,"#B9A88C","start")+f'<line x1="372" y1="{y-24}" x2="590" y2="{y-24}" stroke="#B9A88C" stroke-width="7"/><rect x="620" y="{y-50}" width="100" height="56" rx="28" fill="#E6DED0"/><circle cx="648" cy="{y-22}" r="22" fill="#FFFEFA"/>'
S["20_alarm"] = ("5분만 더, 벌써 다섯 번째", f'''
{T(150,560,0,"Z",64,800,"#8A8173")}{T(200,470,0,"Z",84,800,"#8A8173")}{T(150,370,0,"Z",104,800,"#8A8173")}
{sh(300,300,480,990,60)}<rect x="300" y="300" width="480" height="990" rx="60" fill="#2B2F3D"/>
<rect x="326" y="340" width="428" height="920" rx="40" fill="#FFFEFA"/><rect x="500" y="316" width="80" height="12" rx="6" fill="#1D2130"/>
{al}
<rect x="350" y="1050" width="380" height="180" rx="24" fill="#FCEBC4"/>{T(540,1140,0,"07:20",84,800,"#E2505A")}{T(540,1200,0,"다시 알림",40,700,"#8A8173")}
<circle cx="900" cy="800" r="70" fill="#E2505A"/><path d="M870 770 L930 830 M930 770 L870 830" stroke="#FFFEFA" stroke-width="0"/>{T(900,822,0,"5",64,800,"#FFFEFA")}
''')
# 21 cart
S["21_cart"] = ("1+1이라 샀는데 안 먹어요", f'''
<rect x="290" y="600" width="140" height="220" rx="16" fill="#E2505A"/><rect x="315" y="560" width="90" height="50" rx="10" fill="#B9A88C"/><rect x="300" y="670" width="120" height="70" rx="10" fill="#FFFEFA"/>{T(360,722,0,"소스",40,800,"#E2505A")}
<rect x="450" y="600" width="140" height="220" rx="16" fill="#E2505A"/><rect x="475" y="560" width="90" height="50" rx="10" fill="#B9A88C"/><rect x="460" y="670" width="120" height="70" rx="10" fill="#FFFEFA"/>{T(520,722,0,"소스",40,800,"#E2505A")}
<rect x="610" y="520" width="170" height="300" rx="16" fill="#8DBDB3"/><path d="M610 520 L695 460 L780 520Z" fill="#8DBDB3"/>
<path d="M130 520 H210 L270 1030 H850 L900 650 H240" stroke="#2B2F3D" stroke-width="16" fill="none"/>
<path d="M240 650 H900 L850 1030 H270Z" fill="#2B2F3D" opacity=".12"/>
<path d="M255 780 H880 M265 900 H865 M420 650 V1030 M580 650 V1030 M730 650 V1030" stroke="#2B2F3D" stroke-width="8"/>
<path d="M270 1030 L300 1150 H840" stroke="#2B2F3D" stroke-width="16" fill="none"/>
<circle cx="340" cy="1240" r="50" fill="#2B2F3D"/><circle cx="780" cy="1240" r="50" fill="#2B2F3D"/><circle cx="340" cy="1240" r="18" fill="#CFC5B3"/><circle cx="780" cy="1240" r="18" fill="#CFC5B3"/>
<path d="M{''.join('')}" fill="none"/>
<polygon points="{' '.join(f'{810+(120 if i%2==0 else 92)*math.cos(math.radians(i*22.5-90))},{380+(120 if i%2==0 else 92)*math.sin(math.radians(i*22.5-90))}' for i in range(16))}" fill="#F6C453" stroke="#E7A324" stroke-width="6"/>
{T(810,405,0,"1+1",72,800,"#E2505A")}
''')
# 22 doorlock
keys=""
for r,row in enumerate([["1","2","3"],["4","5","6"],["7","8","9"],["*","0","#"]]):
    for c,k in enumerate(row):
        x=470+c*70; y=720+r*80
        keys+=f'<circle cx="{x}" cy="{y}" r="30" fill="#1D2130"/>'+T(x,y+14,0,k,40,700,"#FFFEFA")
S["22_doorlock"] = ("비밀번호, 또 틀렸어요", f'''
<rect x="260" y="300" width="560" height="1000" rx="14" fill="#B9A88C"/><rect x="284" y="324" width="512" height="976" rx="8" fill="#8A8173"/>
{sh(420,560,240,460,36)}<rect x="420" y="560" width="240" height="460" rx="36" fill="#2B2F3D"/>
<rect x="440" y="590" width="200" height="70" rx="14" fill="#FBE9EA"/>{T(540,642,0,"● ● ● ●",40,800,"#E2505A")}{keys}
<rect x="500" y="1060" width="80" height="160" rx="30" fill="#2B2F3D"/>
{sh(640,400,330,110,24)}<rect x="640" y="400" width="330" height="110" rx="24" fill="#E2505A"/>{T(805,474,0,"5회 틀림",56,800,"#FFFEFA")}
<path d="M600 470 L640 455 L640 485Z" fill="#E2505A"/>
''')
# 23 group photo
ppl=""
for i,(x,c) in enumerate([(280,"#D9875E"),(450,"#F6C453"),(630,"#2B2F3D"),(800,"#1E9E6A")]):
    ppl+=f'<path d="M{x-90} 1000 V900 Q{x-90} 820 {x} 820 Q{x+90} 820 {x+90} 900 V1000Z" fill="{c}"/><circle cx="{x}" cy="{720}" r="72" fill="#FCEBC4"/><path d="M{x-72} 712 Q{x-70} 640 {x} 640 Q{x+70} 640 {x+72} 712 Q{x+30} 670 {x-72} 712Z" fill="#1D2130"/>'
    if i==2: ppl+=f'<path d="M{x-36} 730 q14 12 28 0 M{x+8} 730 q14 12 28 0" stroke="#1D2130" stroke-width="7" fill="none"/>'
    else: ppl+=f'<circle cx="{x-24}" cy="728" r="9" fill="#1D2130"/><circle cx="{x+24}" cy="728" r="9" fill="#1D2130"/>'
    ppl+=f'<path d="M{x-24} 760 q24 22 48 0" stroke="#1D2130" stroke-width="7" fill="none"/>'
S["23_photo"] = ("단체 사진마다 눈 감은 나", f'''
{sh(130,330,820,860,16)}<rect x="130" y="330" width="820" height="860" rx="16" fill="#FFFEFA" transform="rotate(-2 540 760)"/>
<g transform="rotate(-2 540 760)"><rect x="170" y="370" width="740" height="630" rx="6" fill="#8DBDB3"/>
<circle cx="800" cy="470" r="50" fill="#FCEBC4" opacity=".8"/><path d="M170 860 Q400 780 600 850 T910 830 V1000 H170Z" fill="#1E9E6A" opacity=".35"/>
{ppl}<circle cx="630" cy="725" r="104" fill="none" stroke="#E2505A" stroke-width="9"/>
{T(540,1110,0,"졸업 사진 2026",48,700,"#8A8173")}</g>
''')
# 24 power strip
tags=[("히터",220,380),("포트",370,560),("드라이",520,380),("충전기",670,560),("밥솥",820,380)]
cords=""
for lab,x,ty in tags:
    cords+=f'<path d="M{x} 960 C{x} 860 {x+60} 800 {x} {ty+90}" stroke="#2B2F3D" stroke-width="12" fill="none"/>'
    cords+=sh(x-80,ty,160,90,18)+f'<rect x="{x-80}" y="{ty}" width="160" height="90" rx="18" fill="#FFFEFA"/>'+T(x,ty+60,0,lab,40,800)
    cords+=f'<rect x="{x-35}" y="950" width="70" height="80" rx="14" fill="#2B2F3D"/>'
S["24_powerstrip"] = ("멀티탭 하나에 플러그 다섯 개", f'''
{cords}
<path d="M960 1080 C1010 1080 1010 1200 960 1260 L900 1300" stroke="#FFFEFA" stroke-width="18" fill="none"/>
{sh(110,1000,860,140,40)}<rect x="110" y="1000" width="860" height="140" rx="40" fill="#FFFEFA" stroke="#CFC5B3" stroke-width="6"/>
{"".join(f'<circle cx="{x}" cy="1070" r="44" fill="#E6DED0"/><rect x="{x-35}" y="1000" width="70" height="80" rx="14" fill="#2B2F3D"/>' for x in [220,370,520,670,820])}
<rect x="900" y="1040" width="50" height="60" rx="12" fill="#E2505A"/>
<path d="M295 1180 q-18 20 0 40 q18 20 0 40 M445 1180 q-18 20 0 40 q18 20 0 40 M595 1180 q-18 20 0 40 q18 20 0 40 M745 1180 q-18 20 0 40 q18 20 0 40" stroke="#E2505A" stroke-width="10" fill="none"/>
''')
