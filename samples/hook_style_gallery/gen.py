import math, os, sys
OUT = sys.argv[1]
FONT = "file:///home/sejin/Projects/shortform-agent/assets/fonts/"
def T(x,y,s,txt,size=44,w=800,fill="#1D2130",anchor="middle"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="{fill}" text-anchor="{anchor}">{txt}</text>'
def sh(x,y,w,h,rx=20): return f'<rect x="{x}" y="{y+8}" width="{w}" height="{h}" rx="{rx}" fill="rgba(160,128,84,.25)"/>'
def drop(x,y,s=1.0,c="#8DBDB3"):
    return f'<path transform="translate({x} {y}) scale({s})" d="M0 -34 C16 -10 22 2 22 12 A22 22 0 0 1 -22 12 C-22 2 -16 -10 0 -34Z" fill="{c}"/>'
def bubble(x,y,w,txt,dark=True,h=116):
    bg = "#2B2F3D" if dark else "#FFFEFA"; fg = "#FFFEFA" if dark else "#1D2130"
    return sh(x,y,w,h,28)+f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="28" fill="{bg}"/>'+T(x+w/2,y+h/2+16,0,txt,46,700,fg)

def frame(body, cap):
    cw = len(cap)*46+110
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:P;src:url({FONT}Pretendard-SemiBold.otf);font-weight:600}}
@font-face{{font-family:P;src:url({FONT}Pretendard-Bold.otf);font-weight:700}}
@font-face{{font-family:P;src:url({FONT}Pretendard-ExtraBold.otf);font-weight:800}}
html,body{{margin:0;width:1080px;height:1920px;overflow:hidden}} svg{{font-family:P,sans-serif;display:block}}
</style></head><body><svg width="1080" height="1920" viewBox="0 0 1080 1920" xmlns="http://www.w3.org/2000/svg" stroke-linecap="round" stroke-linejoin="round">
<rect width="1080" height="1920" fill="#F4ECE1"/>
<rect x="0" y="-80" width="1080" height="900" rx="70" fill="#E6DCCB"/>
<rect x="0" y="1300" width="1080" height="24" fill="#B9A88C"/>
<rect x="0" y="1324" width="1080" height="596" fill="#D8CAB0"/>
{body}
<rect x="{540-cw/2}" y="1520" width="{cw}" height="112" rx="20" fill="#2B2F3D"/>
{T(540,1593,0,cap,48,700,"#FFFEFA")}
</svg></body></html>'''

S = {}
# 1 weather
rays = "".join(f'<line x1="{540+92*math.cos(a)}" y1="{790+92*math.sin(a)}" x2="{540+122*math.cos(a)}" y2="{790+122*math.sin(a)}" stroke="#E7A324" stroke-width="12"/>' for a in [i*math.pi/4 for i in range(8)])
S["01_weather"] = ("맑다더니 비가 쏟아져요", f'''
<g fill="#8A8173"><rect x="330" y="330" width="420" height="110" rx="55"/><circle cx="440" cy="335" r="80"/><circle cx="580" cy="300" r="105"/></g>
{drop(400,500,1.3)}{drop(540,540,1.3)}{drop(680,500,1.3)}{drop(170,700,1.4)}{drop(250,920,1.2)}{drop(880,720,1.4)}{drop(820,960,1.2)}{drop(190,1140,1.2)}{drop(900,1170,1.2)}
<ellipse cx="200" cy="1300" rx="110" ry="16" fill="#8DBDB3"/><ellipse cx="880" cy="1300" rx="90" ry="14" fill="#8DBDB3"/>
{sh(340,600,400,690,56)}<rect x="340" y="600" width="400" height="690" rx="56" fill="#2B2F3D"/>
<rect x="366" y="640" width="348" height="620" rx="34" fill="#FFFEFA"/><rect x="500" y="616" width="80" height="12" rx="6" fill="#1D2130"/>
{rays}<circle cx="540" cy="790" r="70" fill="#F6C453" stroke="#E7A324" stroke-width="6"/>
{T(540,1000,0,"맑음",84)}{T(540,1092,0,"24°",72,700,"#8A8173")}
<rect x="410" y="1140" width="260" height="70" rx="14" fill="#FCEBC4"/>{T(540,1191,0,"강수 0%",46,800,"#E2505A")}
''')
# 2 fridge
S["02_fridge"] = ("유통기한, 일주일 지났어요", f'''
{sh(70,400,200,230,16)}<rect x="70" y="400" width="200" height="230" rx="16" fill="#FFFEFA"/><path d="M70 416 Q70 400 86 400 H254 Q270 400 270 416 V466 H70Z" fill="#E2505A"/>
{T(170,448,0,"12월",40,800,"#FFFEFA")}{T(170,590,0,"7",120)}
{sh(300,330,460,970,40)}<rect x="300" y="330" width="460" height="970" rx="40" fill="#8DBDB3"/>
<rect x="328" y="360" width="404" height="910" rx="22" fill="#EFE7D9"/>
<path d="M770 340 L930 300 L930 1340 L770 1290Z" fill="#8DBDB3"/><path d="M790 520 L910 500 L910 560 L790 575Z M790 820 L910 808 L910 868 L790 875Z" fill="#E6DED0"/>
<rect x="328" y="620" width="404" height="14" fill="#CFC5B3"/><rect x="328" y="900" width="404" height="14" fill="#CFC5B3"/>
<circle cx="400" cy="572" r="46" fill="#E2505A"/><path d="M400 528 q8 -22 26 -26" stroke="#8A8173" stroke-width="7" fill="none"/>
<rect x="490" y="470" width="90" height="150" rx="18" fill="#F6C453"/><rect x="505" y="440" width="60" height="36" rx="8" fill="#E7A324"/>
<circle cx="660" cy="580" r="40" fill="#1E9E6A"/>
<path d="M440 710 L525 655 L610 710Z" fill="#E6DED0" stroke="#1D2130" stroke-width="5"/>
<rect x="440" y="710" width="170" height="190" fill="#FFFEFA" stroke="#1D2130" stroke-width="5"/>
{T(525,770,0,"우유",52)}<rect x="455" y="800" width="140" height="70" rx="12" fill="#FBE9EA"/>{T(525,850,0,"11.30",44,800,"#E2505A")}
<ellipse cx="525" cy="835" rx="118" ry="62" fill="none" stroke="#E2505A" stroke-width="8" transform="rotate(-6 525 835)"/>
<rect x="360" y="1110" width="200" height="160" rx="20" fill="#F6C453" stroke="#E7A324" stroke-width="6"/><rect x="350" y="1090" width="220" height="34" rx="10" fill="#E7A324"/>
<rect x="610" y="1030" width="80" height="240" rx="24" fill="#D9875E"/><rect x="630" y="990" width="40" height="50" rx="8" fill="#8A8173"/>
''')
# 3 subway
S["03_subway"] = ("반대 방향 열차를 탔어요", f'''
{sh(100,270,880,170,24)}<rect x="100" y="270" width="880" height="170" rx="24" fill="#2B2F3D"/><rect x="100" y="400" width="880" height="40" fill="#1E9E6A"/>
<path d="M100 400 H980 V416 Q980 440 956 440 H124 Q100 440 100 416Z" fill="#1E9E6A"/>
{T(150,365,0,"← 시청",56,800,"#FFFEFA","start")}{T(930,365,0,"성수 →",56,800,"#F6C453","end")}
{sh(230,560,620,740,90)}<rect x="230" y="560" width="620" height="740" rx="90" fill="#8DBDB3"/>
<rect x="320" y="600" width="440" height="110" rx="18" fill="#1D2130"/>{T(540,675,0,"시청 방면",60,800,"#F6C453")}
<rect x="290" y="750" width="500" height="280" rx="34" fill="#2B2F3D"/><path d="M330 1000 L460 790" stroke="#FFFEFA" stroke-opacity=".25" stroke-width="22"/><path d="M420 1000 L520 830" stroke="#FFFEFA" stroke-opacity=".18" stroke-width="14"/>
<rect x="230" y="1070" width="620" height="34" fill="#1E9E6A"/>
<circle cx="330" cy="1170" r="40" fill="#FCEBC4"/><circle cx="750" cy="1170" r="40" fill="#FCEBC4"/>
<rect x="280" y="1240" width="520" height="60" rx="16" fill="#8A8173"/>
<g><circle cx="810" cy="600" r="56" fill="#E2505A"/><path d="M786 576 L834 624 M834 576 L786 624" stroke="#FFFEFA" stroke-width="13"/></g>
<rect x="0" y="1300" width="1080" height="24" fill="#F6C453"/>
''')
# 4 parcel
S["04_parcel"] = ("옆집 문 앞에 놓인 내 택배", f'''
{bubble(330,270,620,"제 택배 어디 갔죠?")}
<rect x="80" y="440" width="380" height="860" rx="14" fill="#B9A88C"/><rect x="104" y="464" width="332" height="836" rx="8" fill="#8A8173"/>
<rect x="170" y="530" width="200" height="90" rx="14" fill="#FFFEFA"/>{T(270,592,0,"1002호",48)}
<circle cx="400" cy="900" r="18" fill="#F6C453"/>
{sh(510,830,460,470,14)}
<path d="M510 840 L540 780 L740 780 L740 840Z M740 840 L740 780 L940 780 L970 840Z" fill="#E8A57F"/>
<rect x="510" y="830" width="460" height="470" rx="10" fill="#D9875E"/><rect x="510" y="830" width="460" height="44" fill="#B9A88C"/>
<rect x="555" y="930" width="370" height="250" rx="16" fill="#FFFEFA"/>
{T(740,996,0,"받는 분",40,600,"#8A8173")}<rect x="600" y="1040" width="280" height="56" rx="10" fill="#F6C453" opacity=".7"/>{T(740,1094,0,"1001호",76,800,"#E2505A")}
''')
# 5 coffee
ticks = "".join(f'<line x1="{790+150*math.sin(a)}" y1="{470-150*math.cos(a)}" x2="{790+130*math.sin(a)}" y2="{470-130*math.cos(a)}" stroke="#1D2130" stroke-width="8"/>' for a in [i*math.pi/6 for i in range(12)])
S["05_coffee"] = ("밤 11시, 샷 추가 커피 한 잔", f'''
<rect x="100" y="290" width="360" height="400" rx="24" fill="#2B2F3D" stroke="#B9A88C" stroke-width="14"/><path d="M280 290 V690 M100 490 H460" stroke="#B9A88C" stroke-width="12"/>
<circle cx="200" cy="400" r="60" fill="#FCEBC4"/><circle cx="228" cy="382" r="54" fill="#2B2F3D"/>
<circle cx="380" cy="380" r="8" fill="#FCEBC4"/><circle cx="340" cy="600" r="7" fill="#FCEBC4"/><circle cx="170" cy="600" r="6" fill="#FCEBC4"/>
{sh(620,300,340,340,170)}<circle cx="790" cy="470" r="170" fill="#FFFEFA" stroke="#1D2130" stroke-width="10"/>{ticks}
<line x1="790" y1="470" x2="742" y2="388" stroke="#1D2130" stroke-width="16"/><line x1="790" y1="470" x2="790" y2="345" stroke="#1D2130" stroke-width="10"/><circle cx="790" cy="470" r="14" fill="#E2505A"/>
<path d="M450 760 q-30 -40 0 -80 q30 -40 0 -80 M530 760 q-30 -40 0 -80 q30 -40 0 -80 M610 760 q-30 -40 0 -80 q30 -40 0 -80" stroke="#8A8173" stroke-width="9" fill="none" opacity=".8"/>
<rect x="110" y="1170" width="860" height="34" rx="12" fill="#B9A88C"/><rect x="170" y="1204" width="28" height="96" fill="#B9A88C"/><rect x="882" y="1204" width="28" height="96" fill="#B9A88C"/>
<ellipse cx="530" cy="1164" rx="270" ry="24" fill="#E6DED0" stroke="#1D2130" stroke-width="6"/>
<path d="M705 880 C820 880 820 1060 690 1060" stroke="#1D2130" stroke-width="40" fill="none"/><path d="M705 880 C820 880 820 1060 690 1060" stroke="#FFFEFA" stroke-width="24" fill="none"/>
<path d="M340 810 H720 L688 1120 Q683 1150 653 1150 H407 Q377 1150 372 1120Z" fill="#FFFEFA" stroke="#1D2130" stroke-width="8"/>
<ellipse cx="530" cy="810" rx="190" ry="30" fill="#8A8173" stroke="#1D2130" stroke-width="8"/>
<rect x="420" y="950" width="220" height="80" rx="40" fill="#FCEBC4"/>{T(530,1007,0,"샷 추가",48,800,"#D9875E")}
''')
# 6 wallet
cards = ""
for i,(c,lab,fg) in enumerate([("#D9875E","영상","#FFFEFA"),("#8DBDB3","음악","#1D2130"),("#F6C453","운동","#1D2130"),("#FFFEFA","AI","#1D2130")]):
    x = 195+i*190
    cards += f'<rect x="{x}" y="{380+ (i%2)*40}" width="170" height="380" rx="18" fill="{c}"/>'+T(x+85,450+(i%2)*40,0,lab,44,800,fg)
coins = "".join(f'<g><circle cx="{x}" cy="{y}" r="42" fill="#F6C453" stroke="#E7A324" stroke-width="7"/>{T(x,y+16,0,"₩",44,800,"#8A8173")}</g>' for x,y in [(340,1250),(520,1200),(700,1255)])
S["06_wallet"] = ("매달 몰래 새는 구독료", f'''
<rect x="140" y="560" width="800" height="560" rx="44" fill="#2B2F3D"/>{cards}
{sh(140,700,800,440,44)}<rect x="140" y="700" width="800" height="440" rx="44" fill="#1D2130"/>
<rect x="170" y="730" width="740" height="380" rx="30" fill="none" stroke="#8A8173" stroke-width="5" stroke-dasharray="16 12"/>
<rect x="290" y="850" width="500" height="130" rx="22" fill="#FBE9EA"/>{T(540,940,0,"매달 −59,000원",62,800,"#E2505A")}
<path d="M430 1140 q20 30 0 50 M560 1140 q-16 20 0 30" stroke="#E7A324" stroke-width="6" fill="none"/>
{coins}
''')
# 7 plant
S["07_plant"] = ("물을 줄수록 시들어요", f'''
<g transform="rotate(22 300 460)"><rect x="170" y="380" width="250" height="180" rx="34" fill="#8DBDB3"/>
<path d="M410 480 L560 420" stroke="#8DBDB3" stroke-width="34"/><rect x="540" y="392" width="40" height="64" rx="10" fill="#8DBDB3" transform="rotate(-20 560 424)"/>
<path d="M200 400 C200 300 380 300 390 400" stroke="#8DBDB3" stroke-width="24" fill="none"/></g>
{drop(560,620,1.0)}{drop(590,720,1.1)}{drop(545,810,1.0)}{drop(600,880,0.9)}
<rect x="340" y="720" width="210" height="96" rx="14" fill="#FFFEFA"/><rect x="438" y="816" width="14" height="150" fill="#B9A88C"/>{T(445,784,0,"매일 3번",44,800,"#E2505A")}
<path d="M640 965 C640 820 660 760 720 740 C780 720 800 780 790 850" stroke="#B9A88C" stroke-width="14" fill="none"/>
<ellipse cx="760" cy="900" rx="28" ry="56" fill="#E7A324" transform="rotate(10 760 900)"/><ellipse cx="800" cy="910" rx="26" ry="50" fill="#E7A324" transform="rotate(-20 800 910)"/>
<ellipse cx="600" cy="860" rx="28" ry="66" fill="#B9A88C" transform="rotate(30 600 860)"/><ellipse cx="690" cy="880" rx="26" ry="60" fill="#B9A88C" transform="rotate(-25 690 880)"/>
<ellipse cx="540" cy="1304" rx="380" ry="22" fill="#8DBDB3"/>
<path d="M340 1000 L740 1000 L690 1300 L390 1300Z" fill="#D9875E"/>
<rect x="310" y="955" width="460" height="64" rx="14" fill="#C9744C"/><rect x="330" y="958" width="420" height="18" rx="9" fill="#8DBDB3"/>
<path d="M360 1019 q-10 60 4 110 M720 1019 q14 70 -4 140 M560 1019 q6 50 -2 80" stroke="#8DBDB3" stroke-width="16" fill="none"/>
''')
# 8 elevator
btn = ""
for (lab,x,y) in [("5",800,650),("6",900,650),("3",800,790),("F",900,790),("1",800,930),("2",900,930)]:
    hi = lab=="F"
    btn += (f'<circle cx="{x}" cy="{y}" r="58" fill="none" stroke="#E2505A" stroke-width="7"/>' if hi else "")+f'<circle cx="{x}" cy="{y}" r="42" fill="{"#F6C453" if hi else "#FFFEFA"}"/>'+T(x,y+16,0,lab,46)
S["08_elevator"] = ("4층 버튼은 왜 F일까?", f'''
<rect x="110" y="300" width="560" height="1000" rx="14" fill="#B9A88C"/>
<rect x="300" y="330" width="180" height="96" rx="16" fill="#1D2130"/>{T(390,400,0,"F",68,800,"#F6C453")}
<rect x="140" y="460" width="246" height="840" fill="#CFC5B3"/><rect x="394" y="460" width="246" height="840" fill="#CFC5B3"/>
<rect x="140" y="460" width="500" height="20" fill="#8A8173" opacity=".5"/>
{sh(730,540,240,470,30)}<rect x="730" y="540" width="240" height="470" rx="30" fill="#2B2F3D"/>{btn}

''')
# 9 pizza
cx,cy,R=540,840,330
def pt(a,r): return (cx+r*math.cos(math.radians(a)), cy+r*math.sin(math.radians(a)))
lines = "".join(f'<line x1="{cx}" y1="{cy}" x2="{pt(a,R)[0]}" y2="{pt(a,R)[1]}" stroke="#E7A324" stroke-width="7"/>' for a in range(-90,270,45))
p1,p2 = pt(-90,R+6),pt(-45,R+6)
miss = f'M{cx} {cy} L{p1[0]} {p1[1]} A{R+6} {R+6} 0 0 1 {p2[0]} {p2[1]}Z'
pep = "".join(f'<circle cx="{pt(a,r)[0]}" cy="{pt(a,r)[1]}" r="30" fill="#E2505A"/>' for a,r in [(-130,200),(-160,110),(160,220),(120,150),(70,230),(30,130),(-10,240),(200,260),(95,60)])
bas = "".join(f'<ellipse cx="{pt(a,r)[0]}" cy="{pt(a,r)[1]}" rx="12" ry="22" fill="#1E9E6A" transform="rotate({a} {pt(a,r)[0]} {pt(a,r)[1]})"/>' for a,r in [(-110,120),(140,90),(50,180),(-20,180),(210,170)])
S["09_pizza"] = ("마지막 한 조각의 주인은?", f'''
{bubble(260,270,560,"셋이서 8조각 나누기")}
<circle cx="{cx}" cy="{cy+8}" r="392" fill="rgba(160,128,84,.25)"/><circle cx="{cx}" cy="{cy}" r="392" fill="#B9A88C"/><circle cx="{cx}" cy="{cy}" r="372" fill="#CFC5B3"/>
<circle cx="{cx}" cy="{cy}" r="{R}" fill="#E7A324"/><circle cx="{cx}" cy="{cy}" r="{R-34}" fill="#F6C453"/>{pep}{bas}{lines}
<path d="{miss}" fill="#CFC5B3"/><path d="{miss}" fill="none" stroke="#E2505A" stroke-width="8" stroke-dasharray="20 14"/>
{T(pt(-67,200)[0],pt(-67,200)[1]+40,0,"?",120,800,"#E2505A")}
''')
# 10 laptop
S["10_laptop"] = ("저장 1초 전, 배터리 1%", f'''
{sh(320,290,380,190,34)}<rect x="320" y="290" width="380" height="190" rx="34" fill="#FFFEFA" stroke="#1D2130" stroke-width="12"/><rect x="700" y="350" width="30" height="70" rx="8" fill="#1D2130"/>
<rect x="344" y="314" width="36" height="142" rx="10" fill="#E2505A"/>{T(540,422,0,"1%",104,800,"#E2505A")}
<path d="M500 500 L540 545 L580 500" fill="none" stroke="#E2505A" stroke-width="10"/>
<rect x="170" y="600" width="740" height="560" rx="30" fill="#2B2F3D"/><rect x="200" y="630" width="680" height="500" rx="14" fill="#FFFEFA"/>
<path d="M200 644 Q200 630 214 630 H866 Q880 630 880 644 V700 H200Z" fill="#E6DED0"/>{T(230,680,0,"보고서_최종_진짜최종",40,700,"#1D2130","start")}
<rect x="240" y="740" width="520" height="22" rx="11" fill="#E6DED0"/><rect x="240" y="785" width="600" height="22" rx="11" fill="#E6DED0"/><rect x="240" y="830" width="440" height="22" rx="11" fill="#E6DED0"/>
{T(260,960,0,"저장 중…",48,800,"#1D2130","start")}{T(820,960,0,"98%",48,800,"#1E9E6A","end")}
<rect x="260" y="1000" width="560" height="44" rx="22" fill="#E6DED0"/><rect x="260" y="1000" width="540" height="44" rx="22" fill="#1E9E6A"/>
<rect x="160" y="1160" width="760" height="30" fill="#B9A88C"/>
{sh(90,1190,900,100,30)}<path d="M90 1190 H990 L960 1270 Q952 1290 930 1290 H150 Q128 1290 120 1270Z" fill="#CFC5B3"/><rect x="440" y="1190" width="200" height="22" rx="11" fill="#B9A88C"/>
''')
# 11 crosswalk
stripes = "".join(f'<rect x="{60+i*130}" y="1080" width="80" height="210" rx="6" fill="#FFFEFA"/>' for i in range(5))
S["11_crosswalk"] = ("남은 3초, 건너도 될까?", f'''
<rect x="0" y="1060" width="1080" height="240" fill="#8A8173"/>{stripes}
<rect x="762" y="780" width="30" height="520" fill="#2B2F3D"/>
{sh(640,280,274,520,44)}<rect x="640" y="280" width="274" height="520" rx="44" fill="#2B2F3D"/>
<circle cx="777" cy="410" r="100" fill="#1D2130"/><circle cx="777" cy="410" r="100" fill="#E2505A" opacity=".18"/>
<circle cx="777" cy="660" r="100" fill="#1E9E6A"/>
<g stroke="#FFFEFA" stroke-width="16" fill="none"><circle cx="784" cy="598" r="16" fill="#FFFEFA" stroke="none"/><path d="M780 630 L768 680 M780 630 L805 665 L825 672 M780 630 L748 652 M768 680 L740 718 M768 680 L800 714"/></g>
{sh(420,520,190,230,26)}<rect x="420" y="520" width="190" height="230" rx="26" fill="#1D2130"/>{T(515,690,0,"3",160,800,"#F6C453")}
<rect x="430" y="770" width="170" height="20" rx="10" fill="#E6DED0"/><rect x="430" y="770" width="40" height="20" rx="10" fill="#E2505A"/>
<g transform="translate(70 170)" stroke="#2B2F3D" stroke-width="18" fill="none"><circle cx="230" cy="790" r="34" fill="#2B2F3D"/><path d="M230 830 L230 930 M230 860 L180 905 M230 860 L285 890 M230 930 L195 1020 M230 930 L270 1015"/></g>
<path d="M110 960 H170 M90 1010 H160 M120 1060 H175" stroke="#2B2F3D" stroke-width="10"/>
''')
# 12 map
S["12_map"] = ("길 안내가 공사 중인 다리로", f'''
{sh(100,290,880,980,30)}<rect x="100" y="290" width="880" height="980" rx="30" fill="#FFFEFA"/>
<path d="M393 290 V1270 M687 290 V1270" stroke="#EFE7D9" stroke-width="6"/>
<path d="M100 470 H980 M250 290 V1270 M840 290 V1270 M100 1080 H980" stroke="#E6DED0" stroke-width="30"/>
<path d="M100 760 C400 700 680 860 980 780 L980 920 C680 1000 400 840 100 900Z" fill="#8DBDB3"/>
<rect x="495" y="740" width="90" height="230" fill="#CFC5B3"/><path d="M495 740 V970 M585 740 V970" stroke="#8A8173" stroke-width="8"/>
<path d="M250 1160 V1080 H540 V470 H760" stroke="#2B2F3D" stroke-width="18" fill="none" stroke-dasharray="1 30"/>
<path d="M250 1160 V1080 H540 V470 H760" stroke="#2B2F3D" stroke-width="16" fill="none"/>
<circle cx="250" cy="1160" r="28" fill="#1D2130" stroke="#FFFEFA" stroke-width="8"/>
<g><rect x="460" y="830" width="160" height="56" rx="10" fill="#FFFEFA" stroke="#E2505A" stroke-width="6"/>
<path d="M480 886 L510 830 M530 886 L560 830 M580 886 L610 830" stroke="#E2505A" stroke-width="18"/></g>
<rect x="640" y="960" width="200" height="80" rx="16" fill="#FBE9EA"/>{T(740,1015,0,"공사 중",46,800,"#E2505A")}
<path d="M760 470 C700 410 700 330 760 330 C820 330 820 410 760 470Z" fill="#E2505A"/><circle cx="760" cy="375" r="20" fill="#FFFEFA"/>
{T(760,560,0,"약속 장소",44,800)}
''')
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"more.py")).read())
os.makedirs(OUT, exist_ok=True)
for k,(cap,body) in S.items():
    open(f"{OUT}/{k}.html","w").write(frame(body,cap))
print(len(S))
