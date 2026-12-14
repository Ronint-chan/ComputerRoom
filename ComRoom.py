"""
Controls:
  W A S D     เดินหน้า/ซ้าย/ถอยหลัง/ขวา
  Mouse       หันมองรอบตัว (หรือใช้ปุ่มลูกศร)
  Arrow keys  หันซ้าย-ขวา / ก้มเงย
  Shift       วิ่ง
  R / F       เพิ่ม / ลดความสูงของสายตา
  C           เปิด/ปิดการชน (ปิด = ทะลุโต๊ะ/บินสำรวจได้)
  TAB         เปิด/ปิดการล็อกเมาส์
  ESC         ออก

ทิศในโมเดล (ยืนหันหน้าเข้าหน้าห้องแบบนักศึกษา):
  หน้าห้อง  = z = 0         กระจกสีเข้ม + จอโปรเจกเตอร์กลาง + แอร์ 2 ตัว
  หลังห้อง  = z = ROOM_D    หน้าต่างบานใหญ่ + ม่านม้วน + แอร์ 2 ตัว
  ผนังซ้าย  = x = 0         ประตูหน้า, หน้าต่างฝ้า 2 แถบ, ขอบหินวางของ, ทีวีแขวน
  ผนังขวา   = x = ROOM_W    กระจกฝ้ากรอบไม้เข้ม, แผงไม้ด้านล่าง, จอโปรเจกเตอร์ด้านข้าง

ภาพรวมการทำงานของโปรแกรม:
  1) init_gl()      ตั้งค่า OpenGL: depth test, แสง 4 ดวง, สร้างลูกบาศก์ต้นแบบ, สร้าง texture พื้น
  2) build_scene()  วาดทุกอย่างในห้อง "ครั้งเดียว" แล้วเก็บไว้ใน display list (scene_list)
  3) main loop      ทุกเฟรม: อ่านคีย์บอร์ด/เมาส์ -> ขยับกล้อง -> เช็กการชน -> gluLookAt -> glCallList(scene_list)
  ทุกชิ้นในห้อง (โต๊ะ จอ เก้าอี้ ผนัง ฯลฯ) สร้างจาก "ลูกบาศก์ 1 หน่วย" ที่ถูกย้าย (translate)
  และยืด/หด (scale) ให้ได้ขนาดตามต้องการ -> ใช้หลัก Transformation ของ Graphic Math โดยตรง

ระบบพิกัด: หน่วยเป็น "เมตร"  แกน X = ความกว้าง (ซ้าย->ขวา)  แกน Y = ความสูง (พื้น->เพดาน)
           แกน Z = ความลึก (หน้าห้อง->หลังห้อง)  จุด (0,0,0) = มุมหน้า-ซ้าย ที่ระดับพื้น
"""
import math                      # sin/cos สำหรับคำนวณทิศการมอง และ ceil
import random                    # สุ่มเม็ดหินบน texture พื้น
import pygame                    # เปิดหน้าต่าง, รับคีย์บอร์ด/เมาส์, จับเวลาเฟรม
from pygame.locals import *      # ค่าคงที่ของ pygame เช่น K_w, QUIT, OPENGL
from OpenGL.GL import *          # คำสั่ง OpenGL หลัก (glBegin, glTranslatef, ...)
from OpenGL.GLU import *         # ตัวช่วย: gluPerspective, gluLookAt, gluBuild2DMipmaps

# =====================================================================
# 1) ค่าคงที่: ขนาดห้องจริง (หน่วย: เมตร)
#    แก้ค่าในส่วนนี้ส่วนเดียว ทั้งห้องจะปรับตามอัตโนมัติ
# =====================================================================
INCH = 0.0254           # 1 นิ้ว = 0.0254 เมตร (ใช้แปลงความสูงห้องที่วัดเป็นนิ้ว)
ROOM_W = 9.0            # กว้าง (แกน X)
ROOM_D = 12.0           # ลึก  (แกน Z)
ROOM_H = 140 * INCH     # สูง  (แกน Y) ≈ 3.556 ม.

# ขนาดโต๊ะ 1 ตัว: ยาว 160 ซม. (แกน X) x ลึก 60.5 ซม. (แกน Z) x สูง 74 ซม. (แกน Y)
DESK_W, DESK_D, DESK_H = 1.60, 0.605, 0.74

# =====================================================================
# 2) การจัดวางโต๊ะนักศึกษา
#    ทุกแถว: [ซ้าย 1 โต๊ะ = 2 ที่] ทางเดิน [กลาง 2 โต๊ะ = 4 ที่] ทางเดิน [ขวา 1 โต๊ะ = 2 ที่]
#    => 8 ที่ต่อแถว x 6 แถว = 48 ที่นั่ง
# =====================================================================
ROWS = 6                # จำนวนแถวโต๊ะ
ROW_Z0 = 3.3            # แนวกลางโต๊ะแถวแรก (หน้าห้องเว้นที่โล่งไว้ ~2.7 ม.)
ROW_PITCH = 1.45        # ระยะแถวถึงแถว (ระยะกลางโต๊ะแถวหนึ่ง ถึงกลางโต๊ะแถวถัดไป)
GAP_LEFT = 0.95         # ระยะจากผนังซ้าย (มีขอบหินยื่นออกมา 0.3 ม.)
GAP_RIGHT = 0.45        # ระยะจากผนังขวา
# ความกว้างทางเดิน = (ความกว้างห้อง - โต๊ะทั้งแถว 4 ตัว - ระยะชิดผนังสองข้าง) แบ่ง 2 ช่อง
AISLE = (ROOM_W - 4 * DESK_W - GAP_LEFT - GAP_RIGHT) / 2
# แต่ละกลุ่มเก็บเป็น (ตำแหน่ง x ขอบซ้ายของกลุ่ม, จำนวนโต๊ะในกลุ่ม)
BLOCKS = [
    (GAP_LEFT, 1),                                  # กลุ่มซ้าย  1 โต๊ะ
    (GAP_LEFT + DESK_W + AISLE, 2),                 # กลุ่มกลาง  2 โต๊ะต่อกัน
    (GAP_LEFT + 3 * DESK_W + 2 * AISLE, 1),         # กลุ่มขวา  1 โต๊ะ
]

# โต๊ะอาจารย์ หน้าห้องด้านขวา (ฝั่งจอด้านข้าง) หันหน้าเข้าหานักศึกษา
TEACHER_X, TEACHER_Z = ROOM_W - 1.45, 1.45

DOOR_Z = 1.0            # ประตูกระจกบนผนังซ้าย ใกล้หน้าห้อง (กึ่งกลางประตูอยู่ที่ z = 1 ม.)
LEDGE_Z0 = 1.75         # ขอบหินใต้หน้าต่างผนังซ้าย เริ่มหลังประตู
TV_Z = 4.6              # ทีวีบนผนังซ้าย
SIDE_SCREEN_Z = 4.4     # จอโปรเจกเตอร์บนผนังขวา

PLAYER_R = 0.2          # รัศมีตัวผู้เล่น (ใช้เช็กการชน ไม่ให้กล้องเข้าใกล้โต๊ะเกิน 20 ซม.)

# =====================================================================
# 3) สี (R, G, B) แต่ละค่าอยู่ระหว่าง 0.0 - 1.0
# =====================================================================
WALL = (0.93, 0.93, 0.91)        # ผนังขาวนวล
FR = (0.24, 0.19, 0.15)          # กรอบอะลูมิเนียม/ไม้สีเข้ม
WOOD_DARK = (0.30, 0.21, 0.15)   # แผงไม้ผนัง
MAPLE = (0.80, 0.69, 0.50)       # ท็อปโต๊ะ
BLACK = (0.05, 0.05, 0.055)      # จอ, คอม, เบาะเก้าอี้
CHROME = (0.78, 0.79, 0.81)      # โครงเหล็กชุบเก้าอี้
GRANITE = (0.74, 0.74, 0.72)     # ขอบหิน
FROST = (0.86, 0.89, 0.89)       # กระจกฝ้า
TINT = (0.40, 0.44, 0.46)        # กระจกหน้าห้อง (มองเห็นทางเดินมืด ๆ)
OUTSIDE = (0.93, 0.95, 0.97)     # หน้าต่างหลังห้อง (แสงจากข้างนอก)
BLIND = (0.82, 0.83, 0.82)       # ม่านม้วน

# =====================================================================
# 4) ตัวแปร global ที่ใช้ร่วมกันทั้งโปรแกรม
# =====================================================================
cube_list = None        # id ของ display list "ลูกบาศก์ต้นแบบ"
floor_tex = None        # id ของ texture พื้นหินขัด
scene_list = None       # id ของ display list ที่เก็บ "ทั้งห้อง"w
colliders = []          # รายการกล่องชนบนพื้น (x0, z0, x1, z1) มองจากด้านบน


# =====================================================================
# 5) ฟังก์ชันพื้นฐานสำหรับวาด
# =====================================================================
def make_cube_list():
    """ลูกบาศก์ขนาด 1 หน่วย กึ่งกลางที่จุดกำเนิด (แทน glutSolidCube)
    สร้างครั้งเดียวเก็บใน display list แล้วเรียกซ้ำได้เร็ว (ไม่ต้องส่ง vertex ใหม่ทุกครั้ง)"""
    global cube_list
    cube_list = glGenLists(1)              # ขอ id สำหรับ display list ใหม่ 1 อัน
    glNewList(cube_list, GL_COMPILE)       # เริ่มบันทึกคำสั่งวาดลง list (ยังไม่วาดจริง)
    h = 0.5                                # ครึ่งหนึ่งของด้าน -> ลูกบาศก์อยู่ช่วง -0.5 ถึง 0.5
    # ลูกบาศก์มี 6 หน้า แต่ละหน้า = (normal ของหน้านั้น, จุดมุม 4 จุดเรียงทวนเข็ม)
    # normal คือเวกเตอร์ตั้งฉากกับหน้า ใช้คำนวณว่าแสงตกกระทบหน้านั้นมากน้อยแค่ไหน
    faces = [
        ((0, 0, 1),  [(-h, -h, h), (h, -h, h), (h, h, h), (-h, h, h)]),      # หน้า +Z
        ((0, 0, -1), [(h, -h, -h), (-h, -h, -h), (-h, h, -h), (h, h, -h)]),  # หน้า -Z
        ((1, 0, 0),  [(h, -h, h), (h, -h, -h), (h, h, -h), (h, h, h)]),      # หน้า +X
        ((-1, 0, 0), [(-h, -h, -h), (-h, -h, h), (-h, h, h), (-h, h, -h)]),  # หน้า -X
        ((0, 1, 0),  [(-h, h, h), (h, h, h), (h, h, -h), (-h, h, -h)]),      # หน้าบน
        ((0, -1, 0), [(-h, -h, -h), (h, -h, -h), (h, -h, h), (-h, -h, h)]),  # หน้าล่าง
    ]
    glBegin(GL_QUADS)                      # วาดเป็นสี่เหลี่ยม (4 vertex ต่อ 1 หน้า)
    for n, vs in faces:
        glNormal3f(*n)
        for v in vs:
            glVertex3f(*v)
    glEnd()
    glEndList()                            # จบการบันทึก list


def box(cx, cy, cz, sx, sy, sz, r, g, b):
    """วาดกล่องสี่เหลี่ยม: กึ่งกลางที่ (cx, cy, cz) ขนาด sx x sy x sz เมตร สี (r, g, b)
    หลักการ (Transformation):  M = Translate(cx,cy,cz) * Scale(sx,sy,sz)
      - Scale ยืดลูกบาศก์ 1x1x1 ให้เป็นขนาดที่ต้องการ
      - Translate ย้ายไปวางที่ตำแหน่งจริง
    glPushMatrix/glPopMatrix = เก็บ/คืนค่าเมทริกซ์ เพื่อไม่ให้การย้ายของชิ้นนี้ไปกระทบชิ้นอื่น"""
    glColor3f(r, g, b)
    glPushMatrix()
    glTranslatef(cx, cy, cz)
    glScalef(sx, sy, sz)
    glCallList(cube_list)
    glPopMatrix()


def box_unlit(cx, cy, cz, sx, sy, sz, r, g, b):
    """เหมือน box() แต่ปิดแสงชั่วคราว -> สีสว่างเท่าเดิมทุกมุมมอง
    ใช้กับของที่ "เปล่งแสงเอง" หรืออยากให้สว่างเสมอ เช่น หลอดไฟ, หน้าจอ, กระจก, เส้นพื้น"""
    glDisable(GL_LIGHTING)
    box(cx, cy, cz, sx, sy, sz, r, g, b)
    glEnable(GL_LIGHTING)


def wall_box(wall, a, y, off, sa, sy, sd, col, unlit=False):
    """วางกล่องติดผนัง (ตัวช่วยให้ไม่ต้องคิดแกน x/z เองทุกครั้ง)
    wall: 'L' ซ้าย(x=0)  'R' ขวา(x=W)  'F' หน้า(z=0)  'B' หลัง(z=D)
    a   : ตำแหน่งตามแนวผนัง (z สำหรับผนังข้าง, x สำหรับผนังหน้า/หลัง)
    off : ระยะยื่นจากผนังเข้ามาในห้อง (วัดถึงกึ่งกลางกล่อง)
    sa  : ขนาดตามแนวผนัง   sy: สูง   sd: ความหนา (ตั้งฉากกับผนัง)"""
    if wall == 'L':
        c = (off, y, a, sd, sy, sa)                # ผนังซ้าย: ความหนาอยู่แกน X, ยาวตามแกน Z
    elif wall == 'R':
        c = (ROOM_W - off, y, a, sd, sy, sa)       # ผนังขวา: วัดระยะจาก x = ROOM_W เข้ามา
    elif wall == 'F':
        c = (a, y, off, sa, sy, sd)                # ผนังหน้า: ความหนาอยู่แกน Z, ยาวตามแกน X
    else:
        c = (a, y, ROOM_D - off, sa, sy, sd)       # ผนังหลัง: วัดระยะจาก z = ROOM_D เข้ามา
    (box_unlit if unlit else box)(*c, *col)


def pane_grid(wall, a0, a1, ys, ncols, glass, frame=FR, fw=0.05):
    """แผงกระจก + กรอบ  บนผนัง wall ตั้งแต่ตำแหน่ง a0 ถึง a1
    ys    = ระดับความสูงของคานนอน เช่น [0.9, 1.9, 2.9] = กระจก 2 ชั้น (0.9-1.9 และ 1.9-2.9)
    ncols = จำนวนช่องแนวนอน (จะมีเสากรอบตั้ง ncols + 1 เส้น)
    glass = สีกระจก   frame = สีกรอบ   fw = ความกว้างของกรอบ (เมตร)"""
    y0, y1 = ys[0], ys[-1]
    am, ym = (a0 + a1) / 2, (y0 + y1) / 2
    # แผ่นกระจกแผ่นเดียวคลุมทั้งช่วง (ไม่รับแสง ให้ดูสว่างเหมือนมีแสงทะลุ)
    wall_box(wall, am, ym, 0.02, a1 - a0, y1 - y0, 0.01, glass, unlit=True)
    # เสากรอบแนวตั้ง แบ่งเท่า ๆ กัน
    for i in range(ncols + 1):
        wall_box(wall, a0 + (a1 - a0) * i / ncols, ym, 0.04, fw, y1 - y0, 0.06, frame)
    # คานกรอบแนวนอน ตามระดับใน ys
    for y in ys:
        wall_box(wall, am, y, 0.04, a1 - a0 + fw, fw, 0.06, frame)


# =====================================================================
# 6) พื้น และ เพดาน
# =====================================================================
def make_floor_texture():
    """สร้างรูปพื้นหินขัด (terrazzo) ด้วยโค้ด ไม่ต้องใช้ไฟล์รูป
    = ภาพขาวดำ 256x256 พื้นเทาอ่อน แล้วสุ่มจุดวงกลมเล็ก ๆ (เม็ดหิน) สีดำ/เทา/ขาว"""
    global floor_tex
    TS = 256                                   # ขนาด texture 256 x 256 pixel
    random.seed(7)                             # seed คงที่ -> สุ่มได้ลายเดิมทุกครั้งที่รัน
    px = [200 + random.randint(0, 12) for _ in range(TS * TS)]   # พื้นหลังเทาอ่อน (200-212)
    for _ in range(1400):                      # เม็ดหินกระจาย (เทา/ดำ/ขาว)
        cx, cy, r = random.randrange(TS), random.randrange(TS), random.randint(1, 3)
        k = random.randrange(10)
        # 10% ขาว, 40% ดำ, 50% เทา
        v = 245 if k == 0 else (random.randint(40, 90) if k < 5 else random.randint(110, 165))
        for dy in range(-r, r + 1):            # ระบายวงกลมรัศมี r
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    # % TS = วนขอบ ทำให้ texture ต่อกันได้ไร้รอยต่อเวลาปูซ้ำ
                    px[((cy + dy) % TS) * TS + (cx + dx) % TS] = v
    data = bytearray()
    for v in px:
        data += bytes((v, v, v))               # ทำเป็น RGB (เทา = R=G=B)
    floor_tex = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, floor_tex)
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)       # ปูซ้ำแนวนอน
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)       # ปูซ้ำแนวตั้ง
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)   # ขยายแล้วเนียน
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)  # ไกลแล้วไม่ลาย
    gluBuild2DMipmaps(GL_TEXTURE_2D, 3, TS, TS, GL_RGB, GL_UNSIGNED_BYTE, bytes(data))


def draw_floor_and_ceiling():
    # ---- พื้นหินขัด (texture ซ้ำทุก 1.2 ม.) ----
    glEnable(GL_TEXTURE_2D)
    glBindTexture(GL_TEXTURE_2D, floor_tex)
    glColor3f(1, 1, 1)                     # สีขาว = ใช้สีจาก texture ตรง ๆ
    t = 0.5                                # แบ่งพื้นเป็นช่องละ 0.5 ม. (หลายช่อง = แสงกระจายสวยกว่า 1 แผ่นใหญ่)
    s = 1 / 1.2                            # อัตราส่วน texture: 1 รูป ต่อ 1.2 ม.
    glNormal3f(0, 1, 0)                    # พื้นหันหน้าขึ้นบน
    glBegin(GL_QUADS)
    nx, nz = math.ceil(ROOM_W / t), math.ceil(ROOM_D / t)
    for i in range(nx):
        for j in range(nz):
            x, z = i * t, j * t
            x1, z1 = min(x + t, ROOM_W), min(z + t, ROOM_D)   # ช่องสุดท้ายไม่ให้เกินผนัง
            # glTexCoord2f = จุดนี้ของพื้นใช้ตำแหน่งไหนของรูป texture
            glTexCoord2f(x * s, z * s);    glVertex3f(x, 0, z)
            glTexCoord2f(x * s, z1 * s);   glVertex3f(x, 0, z1)
            glTexCoord2f(x1 * s, z1 * s);  glVertex3f(x1, 0, z1)
            glTexCoord2f(x1 * s, z * s);   glVertex3f(x1, 0, z)
    glEnd()
    glDisable(GL_TEXTURE_2D)

    # ---- เส้นแบ่งแผ่นพื้น (เส้นทองเหลือง/ขาวในพื้นหินขัด) ทุก 1.2 ม. ----
    # เป็นกล่องบางมาก (สูง 2 มม.) วางเหนือพื้นนิดเดียว เพื่อไม่ให้จมหายไปในพื้น
    line = (0.80, 0.80, 0.77)
    g = 1.2
    k = 1
    while k * g < ROOM_W:                  # เส้นตามแนวลึก (ขนานแกน Z)
        box_unlit(k * g, 0.001, ROOM_D / 2, 0.012, 0.002, ROOM_D, *line)
        k += 1
    k = 1
    while k * g < ROOM_D:                  # เส้นตามแนวกว้าง (ขนานแกน X)
        box_unlit(ROOM_W / 2, 0.001, k * g, ROOM_W, 0.002, 0.012, *line)
        k += 1

    # ---- เพดาน (ไม่รับแสง เพื่อให้ขาวสว่างเหมือนจริง) ----
    # ถ้าเปิดแสง เพดานจะมืดเป็นสีเทา เพราะไฟ 4 ดวงอยู่ต่ำกว่าเพดานแค่นิดเดียว
    glDisable(GL_LIGHTING)
    glColor3f(0.86, 0.86, 0.85)
    glNormal3f(0, -1, 0)                   # เพดานหันหน้าลงล่าง
    glBegin(GL_QUADS)
    for i in range(math.ceil(ROOM_W)):     # แบ่งเป็นช่องละ 1 x 1 ม.
        for j in range(math.ceil(ROOM_D)):
            x0, z0 = i, j
            x1, z1 = min(i + 1, ROOM_W), min(j + 1, ROOM_D)
            glVertex3f(x0, ROOM_H, z0)
            glVertex3f(x1, ROOM_H, z0)
            glVertex3f(x1, ROOM_H, z1)
            glVertex3f(x0, ROOM_H, z1)
    glEnd()
    glEnable(GL_LIGHTING)
    # รอยต่อแผ่นฝ้า (แนวขวางห้อง) ทุก 0.6 ม.
    z = 0.6
    while z < ROOM_D:
        box_unlit(ROOM_W / 2, ROOM_H - 0.002, z, ROOM_W, 0.002, 0.015, 0.76, 0.76, 0.75)
        z += 0.6


# =====================================================================
# 7) ผนังทั้ง 4 ด้าน
# =====================================================================
def draw_walls():
    T = 0.1                                # ความหนาผนัง 10 ซม. (วางไว้นอกห้อง ไม่กินพื้นที่ข้างใน)
    box(-T / 2, ROOM_H / 2, ROOM_D / 2, T, ROOM_H, ROOM_D + 2 * T, *WALL)           # ซ้าย
    box(ROOM_W + T / 2, ROOM_H / 2, ROOM_D / 2, T, ROOM_H, ROOM_D + 2 * T, *WALL)   # ขวา
    box(ROOM_W / 2, ROOM_H / 2, -T / 2, ROOM_W + 2 * T, ROOM_H, T, *WALL)           # หน้า
    box(ROOM_W / 2, ROOM_H / 2, ROOM_D + T / 2, ROOM_W + 2 * T, ROOM_H, T, *WALL)   # หลัง

    # บัวพื้นสีเข้มรอบห้อง สูง 10 ซม.
    for w, L in (('L', ROOM_D), ('R', ROOM_D), ('F', ROOM_W), ('B', ROOM_W)):
        mid = L / 2
        wall_box(w, mid, 0.05, 0.01, L, 0.1, 0.02, (0.35, 0.35, 0.36))

    # รายละเอียดของผนังแต่ละด้าน แยกเป็นฟังก์ชันด้านละ 1 อัน
    draw_left_wall()
    draw_right_wall()
    draw_front_wall()
    draw_back_wall()

    # ท่อร้อยสายไฟสีขาวตามแนวมุมเพดาน (เห็นในรูปทุกด้าน)
    for w, L in (('L', ROOM_D), ('R', ROOM_D), ('F', ROOM_W), ('B', ROOM_W)):
        wall_box(w, L / 2, ROOM_H - 0.12, 0.04, L, 0.04, 0.04, (0.96, 0.96, 0.95))


def draw_left_wall():
    """ผนังซ้าย: ประตูกระจก, ท่อสีเหลือง, ขอบหิน, หน้าต่างฝ้า 2 แถบ, ทีวี, ลำโพง"""
    # ---- ประตูกระจกกรอบเข้ม กว้าง ~0.9 ม. สูง ~2.1 ม. ----
    wall_box('L', DOOR_Z, 1.06, 0.02, 0.86, 2.08, 0.02, (0.70, 0.76, 0.78), unlit=True)  # บานกระจก
    wall_box('L', DOOR_Z, 2.13, 0.04, 1.0, 0.07, 0.07, FR)                  # วงกบบน
    for dz in (-0.47, 0.47):
        wall_box('L', DOOR_Z + dz, 1.06, 0.04, 0.07, 2.12, 0.07, FR)        # วงกบข้าง (ซ้าย/ขวา)
    wall_box('L', DOOR_Z, 0.12, 0.035, 0.86, 0.24, 0.03, FR)                # แผ่นกันเตะ
    wall_box('L', DOOR_Z, 1.05, 0.035, 0.86, 0.06, 0.03, FR)                # คานกลางบาน
    wall_box('L', DOOR_Z + 0.32, 1.05, 0.08, 0.04, 0.30, 0.04, CHROME)      # มือจับ
    # หน้าต่างเล็กเหนือประตู
    pane_grid('L', DOOR_Z - 0.5, DOOR_Z + 0.5, [2.35, 2.85], 1, FROST)
    # ท่อสีเหลืองข้างประตู (สูงจากพื้นถึงเพดาน)
    wall_box('L', DOOR_Z + 0.62, ROOM_H / 2, 0.04, 0.05, ROOM_H, 0.05, (0.95, 0.80, 0.18))
    # ป้ายประกาศข้างประตู
    wall_box('L', DOOR_Z - 0.72, 1.55, 0.01, 0.3, 0.42, 0.01, (0.85, 0.75, 0.35), unlit=True)

    # ---- ขอบหินยื่นออกมาใต้หน้าต่าง (สูง 1 ม. ยื่น 32 ซม.) จากหลังประตูถึงหลังห้อง ----
    L = ROOM_D - LEDGE_Z0
    wall_box('L', LEDGE_Z0 + L / 2, 1.0, 0.16, L, 0.06, 0.32, GRANITE)
    # ---- หน้าต่างฝ้า: แถบหลัก (1.05-2.15 ม.) + แถบบน (2.35-2.85 ม.) แบ่ง 8 ช่อง ----
    pane_grid('L', LEDGE_Z0 + 0.1, ROOM_D - 0.25, [1.05, 2.15], 8, FROST)
    pane_grid('L', LEDGE_Z0 + 0.1, ROOM_D - 0.25, [2.35, 2.85], 8, FROST)

    # ---- ทีวีบนแขนจับยึด เอียงหันเข้าหาห้อง/ก้มลง ----
    wall_box('L', TV_Z, 2.55, 0.08, 0.3, 0.3, 0.16, (0.15, 0.15, 0.15))     # แขนยึด
    glPushMatrix()
    glTranslatef(0.36, 2.5, TV_Z)          # ย้ายไปจุดที่ทีวีแขวน (ห่างผนัง 36 ซม. สูง 2.5 ม.)
    glRotatef(-28.0, 0, 1, 0)              # หมุนรอบแกน Y: หันจอเฉียงไปทางหลังห้อง 28 องศา
    glRotatef(-10.0, 0, 0, 1)              # หมุนรอบแกน Z: ก้มจอลง 10 องศา
    box(0, 0, 0, 0.06, 0.74, 1.28, *BLACK)                                  # ตัวทีวี ~55 นิ้ว
    box_unlit(0.031, 0, 0, 0.002, 0.70, 1.24, 0.10, 0.11, 0.12)             # หน้าจอ
    glPopMatrix()

    # ลำโพงสองข้างทีวี (ห่างจากทีวีข้างละ 2.9 ม.)
    for dz in (-2.9, 2.9):
        wall_box('L', TV_Z + dz, 2.95, 0.12, 0.2, 0.3, 0.18, BLACK)


def draw_right_wall():
    """ผนังขวา: แผงไม้ด้านล่าง, กระจกฝ้ากรอบเข้ม, จอโปรเจกเตอร์ด้านข้าง, ลำโพง"""
    # ---- แผงไม้สีเข้มด้านล่าง สูง 86 ซม. ----
    wall_box('R', ROOM_D / 2, 0.43, 0.015, ROOM_D, 0.86, 0.03, WOOD_DARK)
    z = 0.12
    while z < ROOM_D:                                    # ร่องไม้แนวตั้ง ทุก 12 ซม.
        wall_box('R', z, 0.43, 0.032, 0.012, 0.86, 0.004, (0.18, 0.12, 0.09))
        z += 0.12
    wall_box('R', ROOM_D / 2, 0.87, 0.03, ROOM_D, 0.04, 0.06, FR)           # คิ้วบนแผงไม้
    # ---- กระจกฝ้า 2 ชั้น (0.9-1.95 และ 1.95-2.95 ม.) แบ่ง 10 ช่องตลอดแนวผนัง ----
    pane_grid('R', 0.25, ROOM_D - 0.25, [0.9, 1.95, 2.95], 10, FROST)

    # ---- จอโปรเจกเตอร์ (ดึงลงมา) ห่างผนังเล็กน้อย กว้าง 2.5 ม. สูง 1.9 ม. ----
    z, w = SIDE_SCREEN_Z, 2.5
    wall_box('R', z, 3.07, 0.22, w + 0.2, 0.1, 0.1, (0.92, 0.92, 0.92))     # กล่องม้วนจอ
    wall_box('R', z, 2.07, 0.22, w, 1.9, 0.01, (0.97, 0.97, 0.97), unlit=True)  # ผ้าจอ
    for dz in (-w / 2, w / 2):                                              # ขอบดำซ้าย/ขวา
        wall_box('R', z + dz, 2.07, 0.215, 0.04, 1.9, 0.012, BLACK)
    wall_box('R', z, 3.0, 0.215, w, 0.05, 0.012, BLACK)                    # ขอบดำบน
    wall_box('R', z, 1.12, 0.22, w + 0.04, 0.04, 0.03, (0.2, 0.2, 0.2))   # คานถ่วงล่าง

    # ลำโพงสองข้างจอ
    for dz in (-2.9, 2.9):
        wall_box('R', SIDE_SCREEN_Z + dz, 3.05, 0.12, 0.2, 0.3, 0.18, BLACK)


def draw_front_wall():
    """ผนังหน้า: แผงไม้ล่าง, กระจกสีเข้ม, จอโปรเจกเตอร์กลาง, แอร์ 2 ตัว"""
    wall_box('F', ROOM_W / 2, 0.43, 0.015, ROOM_W, 0.86, 0.03, WOOD_DARK)   # แผงไม้ล่าง
    pane_grid('F', 0.3, ROOM_W - 0.3, [0.9, 1.9, 2.9], 8, TINT)            # กระจกสีเข้ม 2 ชั้น 8 ช่อง

    # ---- จอโปรเจกเตอร์กลางผนังหน้า กว้าง 2.1 ม. ----
    w = 2.1
    wall_box('F', ROOM_W / 2, 3.0, 0.14, w + 0.2, 0.1, 0.1, (0.92, 0.92, 0.92))        # กล่องม้วนจอ
    wall_box('F', ROOM_W / 2, 2.2, 0.14, w, 1.55, 0.01, (0.97, 0.97, 0.97), unlit=True)  # ผ้าจอ
    wall_box('F', ROOM_W / 2, 1.42, 0.14, w + 0.04, 0.04, 0.03, (0.2, 0.2, 0.2))       # คานถ่วงล่าง

    # แอร์ 2 ตัว ห่างจากกึ่งกลางผนังข้างละ 1.7 ม.
    for dx in (-1.7, 1.7):
        air_con('F', ROOM_W / 2 + dx)


def draw_back_wall():
    """ผนังหลัง: หน้าต่างบานใหญ่ 2 ช่อง (เสากลาง) + ม่านม้วน + แอร์ 2 ตัว"""
    col_w = 0.5
    wall_box('B', ROOM_W / 2, ROOM_H / 2, 0.12, col_w, ROOM_H, 0.24, WALL)   # เสากลาง กว้าง 50 ซม.
    # หน้าต่าง 2 ช่อง: ซ้ายของเสา และ ขวาของเสา -> วนสร้างเหมือนกันทั้งสองช่อง
    for a0, a1 in ((0.35, ROOM_W / 2 - col_w / 2 - 0.05),
                   (ROOM_W / 2 + col_w / 2 + 0.05, ROOM_W - 0.35)):
        am, wd = (a0 + a1) / 2, a1 - a0     # am = กึ่งกลางช่อง, wd = ความกว้างช่อง
        wall_box('B', am, 0.84, 0.1, wd + 0.1, 0.04, 0.2, GRANITE)           # ขอบหน้าต่าง
        pane_grid('B', a0, a1, [0.86, 2.9], 7, OUTSIDE, frame=(0.85, 0.86, 0.87), fw=0.04)
        wall_box('B', am, 2.98, 0.1, wd + 0.06, 0.13, 0.13, (0.95, 0.95, 0.95))  # กล่องม่าน
        wall_box('B', am, 2.32, 0.09, wd, 1.2, 0.01, BLIND, unlit=True)         # ม่าน (ดึงลงมา 1.2 ม.)
        wall_box('B', am, 1.72, 0.09, wd, 0.03, 0.02, (0.65, 0.65, 0.65))       # คานล่างม่าน
    for dx in (-1.7, 1.7):
        air_con('B', ROOM_W / 2 + dx)


def air_con(wall, a):
    """แอร์ติดผนัง (wall = ผนังไหน, a = ตำแหน่งตามแนวผนัง) ยาว 1.3 ม."""
    wall_box(wall, a, ROOM_H - 0.42, 0.14, 1.3, 0.27, 0.24, (0.95, 0.95, 0.93))   # ตัวเครื่อง
    wall_box(wall, a, ROOM_H - 0.54, 0.25, 1.18, 0.03, 0.02, (0.62, 0.62, 0.62))  # ช่องลมออก
    wall_box(wall, a, ROOM_H - 0.42, 0.265, 1.2, 0.01, 0.01, (0.80, 0.80, 0.80))  # เส้นแบ่งฝาหน้า


# =====================================================================
# 8) อุปกรณ์บนเพดาน
# =====================================================================
def draw_ceiling_fixtures():
    # ---- คานกลางห้อง (วิ่งจากหน้าไปหลัง) กว้าง 60 ซม. ลึก 50 ซม. ----
    BEAM_W, BEAM_H = 0.6, 0.5
    box(ROOM_W / 2, ROOM_H - BEAM_H / 2, ROOM_D / 2, BEAM_W, BEAM_H, ROOM_D, 1.0, 1.0, 0.99)

    # ---- โคมไฟ 2 หลอด (4 โคมต่อแถว x 4 แถว = 16 โคม) + กล้อง CCTV ข้างโคม ----
    # ตำแหน่ง x: ฝั่งละ 2 โคม สมมาตรรอบคานกลาง  ตำแหน่ง z: 4 แถวจากหน้าไปหลัง
    for lx in (ROOM_W / 2 - 2.85, ROOM_W / 2 - 1.05, ROOM_W / 2 + 1.05, ROOM_W / 2 + 2.85):
        for z in (1.6, 4.5, 7.4, 10.3):
            box(lx, ROOM_H - 0.03, z, 1.30, 0.05, 0.26, 0.86, 0.86, 0.86)        # รางโคม
            for dz in (-0.055, 0.055):                                         # หลอดไฟ 2 หลอด
                box_unlit(lx, ROOM_H - 0.075, z + dz, 1.22, 0.035, 0.035, 1.0, 1.0, 0.97)
            box(lx, ROOM_H - 0.04, z + 0.55, 0.04, 0.08, 0.04, 0.9, 0.9, 0.9)  # ขายึดกล้อง
            box(lx, ROOM_H - 0.11, z + 0.55, 0.065, 0.065, 0.11, *BLACK)       # กล้อง CCTV

    by = ROOM_H - BEAM_H                   # ระดับท้องคาน (ของที่ห้อยใต้คานอ้างอิงจากตรงนี้)
    # ---- โปรเจกเตอร์ห้อยใต้คาน ----
    box(ROOM_W / 2, by - 0.09, 3.0, 0.04, 0.18, 0.04, 0.3, 0.3, 0.3)          # เสาแขวน
    box(ROOM_W / 2, by - 0.24, 3.0, 0.40, 0.13, 0.32, 0.95, 0.95, 0.95)       # ตัวเครื่อง
    box(ROOM_W / 2, by - 0.24, 2.835, 0.08, 0.08, 0.01, 0.1, 0.1, 0.1)       # เลนส์ (หันไปหน้าห้อง)
    # ---- กล้อง PTZ สำหรับสอนออนไลน์ ----
    box(ROOM_W / 2, by - 0.06, 4.8, 0.04, 0.12, 0.04, 0.3, 0.3, 0.3)
    box(ROOM_W / 2, by - 0.18, 4.8, 0.14, 0.16, 0.14, *BLACK)
    # ---- Access point Wi-Fi และเครื่องตรวจจับควัน ----
    box(ROOM_W / 2 + 0.9, ROOM_H - 0.02, 6.0, 0.24, 0.03, 0.24, 0.96, 0.96, 0.96)
    box(ROOM_W / 2 - 1.9, ROOM_H - 0.02, 3.0, 0.12, 0.04, 0.12, 0.96, 0.96, 0.96)


# =====================================================================
# 9) เฟอร์นิเจอร์: ชุดคอม, โต๊ะ, เก้าอี้
#    ใช้ "พิกัดท้องถิ่น" (local coordinate): ออกแบบชิ้นงานรอบจุด (0,0,0) ก่อน
#    แล้วค่อย glTranslatef ไปวางจริง -> วาดได้กี่ชุดก็ได้ด้วยฟังก์ชันเดียว
# =====================================================================
def workstation(x, z, pc_dx, flip):
    """ชุดคอมของผู้ใช้ 1 คน (พิกัดท้องถิ่น: ผู้ใช้นั่งอยู่ทาง +Z)
    x, z  = ตำแหน่งที่นั่ง (กึ่งกลางจอ)   pc_dx = เครื่องคอมวางห่างจากจอไปทางซ้าย/ขวาเท่าไร
    flip  = True -> หมุน 180 องศา (ใช้กับโต๊ะอาจารย์ที่หันหน้าเข้าหาห้อง)"""
    glPushMatrix()
    glTranslatef(x, 0, z)
    if flip:
        glRotatef(180, 0, 1, 0)
    y = DESK_H                             # ทุกชิ้นวางบนโต๊ะ -> อ้างอิงความสูงจากผิวโต๊ะ
    # ---- จอ 24" + ขาตั้ง ----
    box(0, y + 0.006, -0.15, 0.26, 0.012, 0.19, *BLACK)                 # ฐาน
    box(0, y + 0.17, -0.205, 0.07, 0.32, 0.03, 0.08, 0.08, 0.085)       # เสา
    box(0, y + 0.30, -0.18, 0.54, 0.33, 0.022, *BLACK)                  # ตัวจอ 54 x 33 ซม.
    box(0, y + 0.30, -0.20, 0.36, 0.22, 0.03, 0.08, 0.08, 0.085)        # ฝาหลังนูน
    box_unlit(0, y + 0.31, -0.1685, 0.52, 0.30, 0.002, 0.07, 0.075, 0.085)  # หน้าจอ
    # ---- เครื่องคอม SFF ตั้งแนวตั้ง (หน้าเครื่องหันหาผู้ใช้) ----
    box(pc_dx, y + 0.17, -0.12, 0.095, 0.34, 0.30, 0.07, 0.07, 0.08)   # ตัวเครื่อง
    box(pc_dx, y + 0.17, 0.031, 0.085, 0.32, 0.004, 0.14, 0.14, 0.15)  # หน้ากากตะแกรง
    box_unlit(pc_dx, y + 0.31, 0.034, 0.012, 0.012, 0.002, 0.9, 0.9, 0.9)  # ไฟ power
    # ---- คีย์บอร์ด + เมาส์ ----
    box(0, y + 0.012, 0.10, 0.44, 0.024, 0.15, 0.06, 0.06, 0.06)
    box(0.31, y + 0.017, 0.11, 0.06, 0.034, 0.10, 0.05, 0.05, 0.05)
    glPopMatrix()


def desk(xc, zc):
    """โต๊ะ 160x60.5 ท็อปไม้สีอ่อน ขาเหล็กดำแบบตัว T   (xc, zc) = กึ่งกลางโต๊ะ"""
    box(xc, DESK_H - 0.0125, zc, DESK_W, 0.025, DESK_D, *MAPLE)    # ท็อปโต๊ะหนา 2.5 ซม.
    leg = (0.07, 0.07, 0.07)
    for s in (-1, 1):                      # s = -1 ขาซ้าย, s = +1 ขาขวา
        x = xc + s * (DESK_W / 2 - 0.09)   # ขาอยู่ร่นเข้ามาจากขอบโต๊ะ 9 ซม.
        box(x, (DESK_H - 0.025) / 2, zc + 0.04, 0.05, DESK_H - 0.025, 0.05, *leg)   # เสา
        box(x, 0.025, zc, 0.06, 0.05, DESK_D * 0.92, *leg)                          # ขาพื้น
        box(x, DESK_H - 0.045, zc, 0.04, 0.035, DESK_D * 0.85, *leg)                # แขนรับท็อป
        for dz in (-1, 1):                 # ปุ่มยางรองขาหน้า/หลัง
            box(x, 0.01, zc + dz * DESK_D * 0.44, 0.07, 0.02, 0.05, 0.02, 0.02, 0.02)
    box(xc, DESK_H - 0.08, zc - 0.22, DESK_W - 0.25, 0.04, 0.02, *leg)              # คานหลัง


def chair(x, z, flip):
    """เก้าอี้หนังดำ โครงเหล็กชุบโครเมียมแบบขาสกี (sled base)
    พิกัดท้องถิ่น: คนนั่งหันไปทาง -Z, พนักพิงอยู่ทาง +Z"""
    glPushMatrix()
    glTranslatef(x, 0, z)
    if flip:
        glRotatef(180, 0, 1, 0)
    box(0, 0.47, 0, 0.46, 0.08, 0.46, *BLACK)                   # เบาะ (สูงจากพื้น ~47 ซม.)
    box(0, 0.80, 0.235, 0.44, 0.40, 0.06, *BLACK)               # พนักพิง
    t = 0.022                                                   # ท่อเหล็กหนา 2.2 ซม.
    for a in (-0.225, 0.225):                                   # โครงฝั่งซ้าย / ฝั่งขวา
        box(a, t / 2, 0.0, t, t, 0.52, *CHROME)                 # ขาสกีบนพื้น
        box(a, 0.22, -0.25, t, 0.44, t, *CHROME)                # เสาหน้า
        box(a, 0.50, 0.27, t, 1.0, t, *CHROME)                  # เสาหลังขึ้นไปถึงพนัก
        box(a, 0.43, 0.0, t, t, 0.52, *CHROME)                  # รางใต้เบาะ
    box(0, 0.995, 0.27, 0.47, t, t, *CHROME)                    # คานบนพนัก
    glPopMatrix()


def seat_positions():
    """คืนค่า (x ที่นั่ง, z กลางโต๊ะ, pc_dx) ของนักศึกษาทุกที่
    ใช้ร่วมกันทั้งตอนวาด และตอนสร้างกล่องชน -> ตำแหน่งตรงกันเสมอ"""
    out = []
    for r in range(ROWS):
        zc = ROW_Z0 + r * ROW_PITCH                    # แนวกลางโต๊ะของแถว r
        for bx, n in BLOCKS:
            for d in range(n):
                xc = bx + DESK_W * (d + 0.5)           # กึ่งกลางโต๊ะตัวที่ d ในกลุ่ม
                # โต๊ะ 1 ตัว = 2 ที่นั่ง อยู่ห่างกลางโต๊ะข้างละ 40 ซม.
                # เครื่องคอม 2 เครื่องวางคู่กันตรงกลางโต๊ะ ระหว่างจอสองจอ
                out.append((xc - 0.4, zc, 0.345))
                out.append((xc + 0.4, zc, -0.345))
    return out


def chair_z(zc):
    """ตำแหน่ง z ของเก้าอี้ = ขอบหลังโต๊ะ + 12 ซม. (เก้าอี้สอดเข้าใต้โต๊ะบางส่วน)"""
    return zc + DESK_D / 2 + 0.12


def draw_student_desks():
    # ---- โต๊ะ + รางไฟบนพื้น วนทุกแถว ทุกกลุ่ม ----
    for r in range(ROWS):
        zc = ROW_Z0 + r * ROW_PITCH
        for bx, n in BLOCKS:
            for d in range(n):
                desk(bx + DESK_W * (d + 0.5), zc)
            # รางเดินสายไฟอะลูมิเนียมบนพื้น + ปลั๊กพ่วง
            L = DESK_W * n
            box(bx + L / 2, 0.012, zc - 0.05, L + 0.3, 0.024, 0.11, 0.72, 0.73, 0.75)
            for d in range(n):
                box(bx + DESK_W * (d + 0.5), 0.03, zc + 0.08, 0.28, 0.04, 0.06, 0.93, 0.93, 0.91)
    # ---- ชุดคอม + เก้าอี้ ทุกที่นั่ง ----
    for sx, zc, pc_dx in seat_positions():
        workstation(sx, zc, pc_dx, False)
        chair(sx, chair_z(zc), False)

    # ---- โต๊ะอาจารย์ หันหน้าเข้าหาห้อง + แผ่นบังขาสีขาว ----
    desk(TEACHER_X, TEACHER_Z)
    box(TEACHER_X, 0.42, TEACHER_Z + DESK_D / 2 - 0.03, DESK_W - 0.3, 0.55, 0.02, 0.92, 0.92, 0.90)
    workstation(TEACHER_X + 0.2, TEACHER_Z, -0.38, True)       # flip=True หันจอเข้าหาอาจารย์
    box(TEACHER_X - 0.45, DESK_H + 0.01, TEACHER_Z - 0.05, 0.22, 0.02, 0.30, 0.97, 0.97, 0.97)  # เอกสาร
    chair(TEACHER_X + 0.2, TEACHER_Z - DESK_D / 2 - 0.15, True)


# =====================================================================
# 10) การชน (Collision) แบบ AABB บนพื้น 2 มิติ (มองจากด้านบน ใช้แค่ x กับ z)
# =====================================================================
def build_colliders():
    """สร้างรายการสี่เหลี่ยมกันชน (x0, z0, x1, z1) ของทุกอย่างที่เดินทะลุไม่ได้"""
    colliders.clear()
    for r in range(ROWS):                  # โต๊ะ: 1 กลุ่ม = 1 สี่เหลี่ยมยาวทั้งกลุ่ม
        zc = ROW_Z0 + r * ROW_PITCH
        for bx, n in BLOCKS:
            colliders.append((bx, zc - DESK_D / 2, bx + DESK_W * n, zc + DESK_D / 2))
    for sx, zc, _ in seat_positions():     # เก้าอี้ทุกตัว
        cz = chair_z(zc)
        colliders.append((sx - 0.24, cz - 0.27, sx + 0.24, cz + 0.29))
    colliders.append((TEACHER_X - DESK_W / 2, TEACHER_Z - DESK_D / 2,     # โต๊ะอาจารย์
                      TEACHER_X + DESK_W / 2, TEACHER_Z + DESK_D / 2))
    cz = TEACHER_Z - DESK_D / 2 - 0.15                                    # เก้าอี้อาจารย์
    colliders.append((TEACHER_X - 0.04, cz - 0.29, TEACHER_X + 0.44, cz + 0.27))
    colliders.append((0.0, LEDGE_Z0, 0.32, ROOM_D))          # ขอบหินผนังซ้าย


def build_scene():
    """วาดทั้งห้องครั้งเดียว บันทึกลง display list
    -> ทุกเฟรมแค่เรียก glCallList(scene_list) ไม่ต้องคำนวณกล่องหลายพันชิ้นใหม่ ทำให้ลื่น"""
    global scene_list
    scene_list = glGenLists(1)
    glNewList(scene_list, GL_COMPILE)
    draw_floor_and_ceiling()
    draw_walls()
    draw_ceiling_fixtures()
    draw_student_desks()
    glEndList()


def blocked(x, z, collide):
    """เช็กว่าตำแหน่ง (x, z) เดินเข้าไปไม่ได้ใช่ไหม -> True = ชน
    1) ห้ามออกนอกห้อง (เว้นจากผนัง M = 20 ซม.) ทำงานเสมอแม้ปิดการชน
    2) ถ้าเปิดการชน: ตรวจทุกกล่องใน colliders โดยขยายกล่องออกไปเท่ารัศมีผู้เล่น
       ถ้าจุด (x, z) อยู่ในกล่องที่ขยายแล้ว = ชน"""
    M = 0.2
    if x < M or x > ROOM_W - M or z < M or z > ROOM_D - M:
        return True
    if not collide:
        return False
    for x0, z0, x1, z1 in colliders:
        if x0 - PLAYER_R < x < x1 + PLAYER_R and z0 - PLAYER_R < z < z1 + PLAYER_R:
            return True
    return False


# =====================================================================
# 11) ตั้งค่า OpenGL: กล้อง, แสง
# =====================================================================
# ตำแหน่งหลอดไฟ 4 ดวง (x, y, z, w) กระจายเป็น 4 มุมของห้อง ใต้เพดาน 30 ซม.
# w = 1 หมายถึง "ไฟแบบจุด" (point light) ถ้า w = 0 จะเป็นแสงแบบทิศทาง (เช่น แดด)
LIGHT_POS = [(ROOM_W * 0.25, ROOM_H - 0.3, ROOM_D * 0.25, 1),
             (ROOM_W * 0.75, ROOM_H - 0.3, ROOM_D * 0.25, 1),
             (ROOM_W * 0.25, ROOM_H - 0.3, ROOM_D * 0.75, 1),
             (ROOM_W * 0.75, ROOM_H - 0.3, ROOM_D * 0.75, 1)]


def reshape(w, h):
    """ตั้งค่า Projection (เลนส์กล้อง) ทุกครั้งที่ขนาดหน้าต่างเปลี่ยน"""
    h = max(h, 1)                          # กันหารด้วย 0
    glViewport(0, 0, w, h)                 # วาดเต็มหน้าต่าง
    glMatrixMode(GL_PROJECTION)
    glLoadIdentity()
    # Perspective projection: มุมมองแนวตั้ง 70 องศา, อัตราส่วนจอ w/h,
    # ใกล้สุด 0.05 ม., ไกลสุด 60 ม. (ของที่อยู่นอกช่วงนี้จะไม่ถูกวาด)
    gluPerspective(70.0, w / h, 0.05, 60.0)
    glMatrixMode(GL_MODELVIEW)


def init_gl():
    glClearColor(0.7, 0.75, 0.8, 1.0)      # สีพื้นหลัง (ปกติไม่เห็น เพราะอยู่ในห้องปิด)
    glEnable(GL_DEPTH_TEST)                # Z-buffer: ของที่อยู่ใกล้บังของที่อยู่ไกลถูกต้อง
    glEnable(GL_NORMALIZE)                 # ปรับ normal ให้ยาว 1 ใหม่หลัง glScalef (ไม่งั้นแสงเพี้ยน)
    glShadeModel(GL_SMOOTH)                # ไล่สีแสงเงาแบบนุ่ม (Gouraud shading)
    glEnable(GL_LIGHTING)                  # เปิดระบบแสง
    glEnable(GL_COLOR_MATERIAL)            # ให้ glColor3f กำหนดสีวัสดุได้เลย
    glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
    # แสงรอบทิศ (ambient) 0.55 = ความสว่างขั้นต่ำ แม้ด้านที่ไม่โดนไฟก็ไม่มืดสนิท
    glLightModelfv(GL_LIGHT_MODEL_AMBIENT, (0.55, 0.55, 0.56, 1.0))
    for i in range(4):                     # เปิดไฟ 4 ดวง (GL_LIGHT0 - GL_LIGHT3)
        glEnable(GL_LIGHT0 + i)
        glLightfv(GL_LIGHT0 + i, GL_DIFFUSE, (0.34, 0.34, 0.33, 1.0))  # ความแรงแสงกระจาย
        glLightfv(GL_LIGHT0 + i, GL_AMBIENT, (0.0, 0.0, 0.0, 1.0))
    make_cube_list()                       # ลำดับสำคัญ: ต้องมีลูกบาศก์ต้นแบบก่อน build_scene
    make_floor_texture()
    build_colliders()
    build_scene()


def set_capture(on):
    """ล็อกเมาส์ไว้ในหน้าต่าง (on=True) เพื่อหมุนมองได้ไม่จำกัด / ปลดล็อก (on=False)"""
    pygame.event.set_grab(on)
    pygame.mouse.set_visible(not on)
    pygame.mouse.get_rel()      # เคลียร์ค่าสะสม


# =====================================================================
# 12) main: วนลูปหลักของโปรแกรม (ทำงานประมาณ 60 รอบต่อวินาที)
# =====================================================================
def main():
    pygame.init()
    pygame.display.set_caption("3D Computer Room Walkthrough | WASD + Mouse, Shift=run, C=collision, TAB=mouse, ESC=quit")
    size = (1280, 720)
    pygame.display.set_mode(size, DOUBLEBUF | OPENGL | RESIZABLE)   # หน้าต่าง OpenGL แบบ double buffer
    init_gl()
    reshape(*size)

    # ---- สถานะกล้อง (ตัวผู้เล่น) ----
    cam_x, cam_y, cam_z = ROOM_W / 2, 1.6, ROOM_D - 0.5   # เริ่มยืนหลังห้อง ตรงกลาง สายตาสูง 1.6 ม.
    yaw, pitch = 0.0, 0.0            # yaw=0 มองไปทางด้านหน้าห้อง (-Z)  (yaw = หันซ้ายขวา, pitch = ก้มเงย)
    collide = True
    capture = True
    set_capture(True)
    clock = pygame.time.Clock()
    lim = math.radians(89)           # จำกัดก้ม/เงยไม่เกิน 89 องศา (ถ้าถึง 90 กล้องจะพลิก)
    running = True

    while running:
        # dt = เวลาที่ผ่านไปของเฟรมนี้ (วินาที) -> ความเร็วเดินเท่ากันไม่ว่าเครื่องเร็วหรือช้า
        dt = min(clock.tick(60) / 1000.0, 0.05)

        # ---- ปุ่มที่กดครั้งเดียว (event) ----
        for e in pygame.event.get():
            if e.type == QUIT:
                running = False
            elif e.type == KEYDOWN:
                if e.key == K_ESCAPE:
                    running = False
                elif e.key == K_TAB:
                    capture = not capture
                    set_capture(capture)
                elif e.key == K_c:
                    collide = not collide
                    print("collision:", "ON" if collide else "OFF")

        # ปรับ viewport ถ้าหน้าต่างเปลี่ยนขนาด
        w, h = pygame.display.get_surface().get_size()
        if (w, h) != size:
            size = (w, h)
            reshape(w, h)

        # ---- หันมอง: เมาส์เลื่อนกี่ pixel -> หมุนกี่ radian (0.0025 = ความไวเมาส์) ----
        if capture:
            dx, dy = pygame.mouse.get_rel()
            yaw += dx * 0.0025
            pitch -= dy * 0.0025
        keys = pygame.key.get_pressed()    # ปุ่มที่ "กดค้าง" อยู่
        if keys[K_LEFT]:  yaw -= 1.6 * dt
        if keys[K_RIGHT]: yaw += 1.6 * dt
        if keys[K_UP]:    pitch += 1.2 * dt
        if keys[K_DOWN]:  pitch -= 1.2 * dt
        pitch = max(-lim, min(lim, pitch))

        # ---- เดิน: ใช้ตรีโกณมิติแปลงมุม yaw เป็นเวกเตอร์ทิศบนพื้น ----
        fx, fz = math.sin(yaw), -math.cos(yaw)       # ทิศหน้า
        rx, rz = math.cos(yaw), math.sin(yaw)        # ทิศขวา (ตั้งฉากกับทิศหน้า)
        mx = mz = 0.0
        if keys[K_w]: mx += fx; mz += fz
        if keys[K_s]: mx -= fx; mz -= fz
        if keys[K_d]: mx += rx; mz += rz
        if keys[K_a]: mx -= rx; mz -= rz
        length = math.hypot(mx, mz)
        if length > 0:
            run = keys[K_LSHIFT] or keys[K_RSHIFT]
            # หารด้วย length = normalize เวกเตอร์ -> เดินเฉียง (W+D) ไม่เร็วกว่าเดินตรง
            sp = (4.0 if run else 1.8) * dt / length   # เดิน 1.8 ม./วินาที, วิ่ง 4 ม./วินาที
            nx, nz = cam_x + mx * sp, cam_z + mz * sp
            if not blocked(nx, cam_z, collide):      # แยกแกนให้ไถลไปตามผนัง/โต๊ะได้
                cam_x = nx
            if not blocked(cam_x, nz, collide):
                cam_z = nz
        if keys[K_r]: cam_y += 1.2 * dt              # ลอยขึ้น
        if keys[K_f]: cam_y -= 1.2 * dt              # ย่อลง
        cam_y = max(0.3, min(ROOM_H - 0.2, cam_y))   # ไม่ให้ทะลุพื้น/เพดาน

        # ---- วาด ----
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)   # ล้างภาพเก่า + ค่า depth
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        # เวกเตอร์ทิศที่มอง (3 มิติ) จากมุม yaw + pitch  (พิกัดทรงกลม -> พิกัดฉาก)
        dxv = math.sin(yaw) * math.cos(pitch)
        dyv = math.sin(pitch)
        dzv = -math.cos(yaw) * math.cos(pitch)
        # gluLookAt(ตาอยู่ที่ไหน, มองไปที่จุดไหน, ทิศด้านบนของกล้อง = +Y)
        gluLookAt(cam_x, cam_y, cam_z, cam_x + dxv, cam_y + dyv, cam_z + dzv, 0, 1, 0)

        # ต้องตั้งตำแหน่งไฟ "หลัง" gluLookAt ไฟจึงติดอยู่กับห้อง ไม่ขยับตามกล้อง
        for i, p in enumerate(LIGHT_POS):
            glLightfv(GL_LIGHT0 + i, GL_POSITION, p)

        glCallList(scene_list)             # วาดทั้งห้องที่เตรียมไว้ใน display list
        pygame.display.flip()              # สลับ buffer -> แสดงภาพเฟรมใหม่บนจอ

    pygame.quit()


if __name__ == "__main__":
    main()