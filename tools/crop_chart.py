import sys, json
from PIL import Image, ImageDraw
chart = Image.open(sys.argv[1]).convert("RGB")
C = {
"Perditio":(32,55),"Vacuos":(383,55),"Tenebrae":(593,55),"Alienis":(676,55),"Vitium":(676,107),
"Praecantatio":(590,130),"Auram":(676,158),"Fames":(590,200),"Sensus":(676,240),"Vinculum":(590,270),
"Aer":(32,268),"Lux":(385,268),"Ignis":(32,320),"Potentia":(385,322),"Venenum":(590,320),
"Corpus":(676,350),"Tempestas":(190,360),"Aqua":(32,400),"Volatus":(590,398),"Spiritus":(590,450),
"Terra":(32,452),"Victus":(200,452),"Mortuus":(385,452),"Sano":(385,502),"Exanimis":(590,502),
"Telum":(922,450),"Machina":(922,500),"Motus":(385,580),"Bestia":(590,582),"Pannus":(922,582),
"Lucrum":(824,552),"Instrumentum":(824,632),"Limus":(385,685),"Permutatio":(590,685),
"Cognitio":(676,685),"Humanus":(738,685),"Fabrico":(922,685),"Ordo":(32,705),"Gelum":(385,752),
"Iter":(590,806),"Messis":(824,857),"Meto":(922,857),"Perfodio":(824,950),"Metallum":(385,920),
"Vitreus":(385,1000),"Herba":(590,1035),"Arbor":(676,1035),"Tutamen":(922,1070)}
print(len(C))
S=40; cols=8; names=list(C)
sheet=Image.new("RGB",(cols*S*3, ((len(names)+cols-1)//cols)*(S*3+14)),"white")
d=ImageDraw.Draw(sheet)
for i,n in enumerate(names):
    cx,cy=C[n]
    im=chart.crop((cx-S//2,cy-S//2,cx+S//2,cy+S//2)).resize((S*3,S*3),Image.NEAREST)
    x=(i%cols)*S*3; y=(i//cols)*(S*3+14)
    sheet.paste(im,(x,y+14)); d.text((x+2,y),n,fill="black")
sheet.save(sys.argv[2])
