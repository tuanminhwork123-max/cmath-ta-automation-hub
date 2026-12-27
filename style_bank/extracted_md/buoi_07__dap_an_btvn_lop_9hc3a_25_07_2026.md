---
source_file: Buoi_07__Dap_an_BTVN_lop_9HC3A_25_07_2026.pdf
grade: 9
topics: ham_so_do_thi, hinh_hoc_tam_giac_tu_giac, bat_dang_thuc_cuc_tri
---

<!-- Trang 1 -->
Câu lạc bộToán Học Muôn Màu
HỆTHỨC LƯỢNG 4
Lớp: Toán Cận Chuyên 9HC3A
Ngày học: 25/07/2026
Trợgiảng: Nguyễn Tuấn Minh
Danh sách BTVN: Bài 4g, Bài 6, Bài 7, Bài 8, Bài 9, Bài 10, Bài 11, Bài 12.
Bài 4g*: Cho tam giác ABC nhọn có trực tâm H, ba đường cao AD, BE, CF. Ký hiệu
A, B, C lần lượt là sốđo của [
BAC, [
ABC, [
BCA. Chứng minh rằng:
cos A + cos B + cos C ≤3
2
Đẳng thức xảy ra khi nào?
Lời giải:
Xét ∆ABE vuông tại E và ∆ACF vuông tại F, ta có:
cos A = AE
AB và cos A = AF
AC
Nhân hai đẳng thức theo vế:
cos2 A = AE · AF
AB · AC ⇒cos A =
r
AE · AF
AB · AC =
r
AE
AC · AF
AB
Áp dụng bất đẳng thức Cauchy (AM-GM) cho hai sốdương AE
AC và AF
AB :
1

<!-- Trang 2 -->
Câu lạc bộToán Học Muôn Màu
cos A =
r
AE
AC · AF
AB ≤1
2
AE
AC + AF
AB

Tương tự, ta có:
cos B ≤1
2
BF
BA + BD
BC

cos C ≤1
2
CD
CB + CE
CA

Cộng ba bất đẳng thức trên theo vế:
cos A + cos B + cos C ≤1
2
AF
AB + BF
AB

+
AE
AC + CE
AC

+
BD
BC + CD
BC

= 1
2
AF + BF
AB
+ AE + CE
AC
+ BD + CD
BC

= 1
2
AB
AB + AC
AC + BC
BC

= 1
2(1 + 1 + 1) = 3
2
(ĐPCM)
Đẳng thức xảy ra ⇐⇒AE
AC = AF
AB ,
BF
BA = BD
BC ,
CD
CB = CE
CA.
Mặt khác, do AE = AB cos A và AF = AC cos A, nên:
AE
AC = AF
AB ⇐⇒AB cos A
AC
= AC cos A
AB
⇐⇒AB2 = AC2 ⇐⇒AB = AC.
Tương tự: BF
BA = BD
BC ⇐⇒BC = AB và CD
CB = CE
CA ⇐⇒AC = BC.
Vậy đẳng thức xảy ra ⇐⇒AB = BC = CA ⇐⇒∆ABC đều.
Bài 6 (Công thức tính đường phân giác trong): Cho tam giác ABC nhọn có đường
phân giác trong AD. Đặt CA = b, AB = c. Chứng minh rằng:
AD = 2bc
b + c · cos A
2
Lời giải:
2

<!-- Trang 3 -->
Câu lạc bộToán Học Muôn Màu
Áp dụng công thức tính diện tích ởBài 3: SABC = 1
2bc sin A.
Do AD là đường phân giác trong góc A nên \
BAD = \
CAD = A
2 .
Ta có diện tích tam giác ABC: SABC = SABD + SADC
⇒1
2bc sin A = 1
2c · AD · sin A
2 + 1
2b · AD · sin A
2
⇒1
2bc sin A = 1
2(b + c) · AD · sin A
2
Sửdụng công thức sin A = 2 sin A
2 cos A
2 , thay vào đẳng thức trên:
1
2bc

2 sin A
2 cos A
2

= 1
2(b + c) · AD · sin A
2
⇒bc cos A
2 = 1
2(b + c) · AD ⇒AD = 2bc
b + c · cos A
2
(ĐPCM)
Bài 7: Cho tam giác ABC nhọn. Đặt BC = a, CA = b, AB = c.
a) Chứng minh rằng a = b · cos C + c · cos B.
b) Giảsửsin A + sin B = 2 sin C. Chứng minh rằng 1
ha
+ 1
hb
= 2
hc
với ha, hb, hc lần lượt
là độdài đường cao tương ứng với cạnh a, b, c.
Lời giải:
3

<!-- Trang 4 -->
Câu lạc bộToán Học Muôn Màu
a)
Kẻđường cao AH ⊥BC (H ∈BC).
Vì ∆ABC nhọn nên điểm H nằm giữa B và C.
Trong ∆ABH vuông tại H: BH = AB · cos B = c · cos B.
Trong ∆ACH vuông tại H: CH = AC · cos C = b · cos C.
Do H nằm giữa B, C nên: a = BC = BH + CH = b · cos C + c · cos B
(ĐPCM)
b)
Theo định lý hàm sốsin (Bài 1):
a
sin A =
b
sin B =
c
sin C = 2R ⇒sin A = a
2R, sin B = b
2R, sin C = c
2R
Thay vào giảthiết sin A + sin B = 2 sin C:
a
2R + b
2R = 2 · c
2R ⇒a + b = 2c
(∗)
Mặt khác, diện tích tam giác ABC được tính theo các đường cao:
S = 1
2aha = 1
2bhb = 1
2chc ⇒a = 2S
ha
, b = 2S
hb
, c = 2S
hc
Thay vào (∗) ta được:
2S
ha
+ 2S
hb
= 2 · 2S
hc
⇒1
ha
+ 1
hb
= 2
hc
(ĐPCM)
Bài 8: Cho tam giác ABC vuông tại A có bB < 45◦. HạAH ⊥BC tại H. Gọi E, F lần
lượt là hình chiếu của H lên AB, AC. Chứng minh rằng:
a) BH = BC · cos2 B; CH = BC · sin2 B.
4

<!-- Trang 5 -->
Câu lạc bộToán Học Muôn Màu
b) AH = BC · sin 2B
2
.
c) BE = BC · cos3 B; CF = BC · cos3 C.
d)
3√
BE2 +
3√
CF 2 =
3√
BC2.
Lời giải:
a)
Trong ∆ABC vuông tại A: AB = BC · cos B, AC = BC · sin B.
Trong ∆ABH vuông tại H: BH = AB · cos B = (BC · cos B) · cos B = BC · cos2 B.
Trong ∆ACH vuông tại H: CH = AC · sin B = (BC · sin B) · sin B = BC · sin2 B
(ĐPCM)
b)
Trong ∆ABH vuông tại H:
AH = AB · sin B = (BC · cos B) · sin B = BC · sin B cos B = BC · sin 2B
2
(ĐPCM)
c)
Trong ∆BHE vuông tại E: BE = BH · cos B = (BC · cos2 B) · cos B = BC · cos3 B.
Trong ∆CHF vuông tại F: CF = CH · cos C = (BC · sin2 B) · cos C = BC · cos3 C
(ĐPCM)
d)
Ta có BE = BC · cos3 B và CF = BC · cos3 C = BC · sin3 B (vì cos C = sin B).
⇒
3√
BE2 =
3p
(BC · cos3 B)2 =
3√
BC2 · cos2 B
⇒
3√
CF 2 =
3q
(BC · sin3 B)2 =
3√
BC2 · sin2 B
Cộng hai đẳng thức trên:
3√
BE2 +
3√
CF 2 =
3√
BC2(cos2 B + sin2 B) =
3√
BC2 · 1 =
3√
BC2
(ĐPCM)
5

<!-- Trang 6 -->
Câu lạc bộToán Học Muôn Màu
Bài 9: Cho hình bình hành ABCD có \
ADC < 90◦. Gọi H, K lần lượt là hình chiếu của B
lên DC, DA. Chứng minh rằng:
a) ∆ABK ∼∆CBH.
b) ∆BHK ∼∆ADB.
c) HK = BD · sin \
ADC.
Lời giải:
a)
Vì ABCD là hình bình hành nên \
BAD + \
ADC = 180◦.
Vì \
ADC < 90◦⇒\
BAD > 90◦, suy ra K nằm trên tia đối của tia AD.
⇒\
BAK = 180◦−\
BAD = \
ADC = \
BCD.
Xét ∆ABK và ∆CBH có:
\
AKB = \
BHC = 90◦
\
BAK = \
BCH
)
⇒∆ABK ∼∆CBH
(g −g)
(ĐPCM)
b)
Từ∆ABK ∼∆CBH ⇒BK
BH = AB
CB = AB
AD ⇒BK
AB = BH
AD .
Lại có: \
KBA = 90◦−\
BAK = 90◦−\
BCH = \
CBH.
Suy ra \
KBH = \
KBC −\
HBC = (\
KBA + [
ABC) −\
HBC = [
ABC = \
DAB.
Xét ∆BHK và ∆ADB có:
BH
AD = BK
AB
\
KBH = \
DAB



⇒∆BHK ∼∆ADB
(c −g −c)
(ĐPCM)
6

<!-- Trang 7 -->
Câu lạc bộToán Học Muôn Màu
c)
Từ∆BHK ∼∆ADB, ta có tỉsốđồng dạng:
HK
BD = BH
AD .
Trong ∆BHC vuông tại H: BH = BC · sin bC = AD · sin \
ADC.
⇒BH
AD = sin \
ADC.
Vậy HK = BD · sin \
ADC
(ĐPCM)
Bài 10: Cho tam giác ABC vuông tại A.
a) Dựng đường phân giác trong AD. Chứng minh rằng
√
2
AD =
1
AB +
1
AC .
b) GiảsửAB < AC. Dựng đường phân giác ngoài AE (E nằm trên BC). Chứng minh
rằng
√
2
AE =
1
AB −
1
AC .
Lời giải:
7

<!-- Trang 8 -->
Câu lạc bộToán Học Muôn Màu
a)
Áp dụng công thức đường phân giác trong (kết quảBài 6):
AD = 2 · AB · AC
AB + AC · cos A
2
Do ∆ABC vuông tại A ⇒bA = 90◦⇒A
2 = 45◦⇒cos 45◦=
√
2
2 .
⇒AD = 2 · AB · AC
AB + AC ·
√
2
2 =
√
2 · AB · AC
AB + AC
⇒
√
2
AD = AB + AC
AB · AC =
1
AB +
1
AC
(ĐPCM)
b)
KẻEM ⊥AC (M ∈AC) và EN ⊥AB (N ∈AB).
Vì ∆ABC vuông tại A nên AB ⊥AC ⇒EM ∥AB và EN ∥AC.
Do AE là đường phân giác ngoài góc A nên \
EAN = \
EAM = 45◦.
Trong ∆AEM vuông tại M và ∆AEN vuông tại N:
EM = EN = AE · sin 45◦=
√
2
2 AE.
Vì AB < AC nên điểm B nằm giữa C và E ⇒CE −BE = BC.
Áp dụng định lý Thales trong ∆CAB đối với EM ∥AB và EN ∥AC:
EM
AB = CE
CB và EN
AC = BE
BC
Trừhai đẳng thức theo vế:
EM
AB −EN
AC = CE −BE
BC
= BC
BC = 1
Thay EM = EN =
√
2
2 AE vào đẳng thức trên:
√
2
2 AE
AB
−
√
2
2 AE
AC
= 1 ⇒
√
2
2 AE
 1
AB −
1
AC

= 1 ⇒
√
2
AE =
1
AB −
1
AC
(ĐPCM)
Bài 11: Chứng minh rằng tam giác nhọn có hai đường phân giác trong bằng nhau là tam
giác cân.
Lời giải:
8

<!-- Trang 9 -->
Câu lạc bộToán Học Muôn Màu
Giảsử∆ABC nhọn có hai đường phân giác trong AD = BE (D ∈BC, E ∈AC).
Theo công thức tính độdài đường phân giác (Bài 6):
AD = 2bc
b + c · cos A
2 và BE = 2ac
a + c · cos B
2
Do AD = BE ⇒
b
b + c · cos A
2 =
a
a + c · cos B
2
(1)
Giảsửphản chứng a̸ = b. Không mất tính tổng quát, giảsửa > b.
+ Với a > b > 0 ⇒a(b + c) = ab + ac > ab + bc = b(a + c) ⇒
a
a + c >
b
b + c
(2)
+ Trong ∆ABC, vì a > b ⇒bA > bB ⇒A
2 > B
2 .
Do ∆ABC nhọn nên 0 < B
2 < A
2 < 45◦⇒cos A
2 < cos B
2
(3)
Từ(2) và (3) suy ra:
b
b + c · cos A
2 <
a
a + c · cos B
2 , mâu thuẫn với (1).
Trường hợp a < b chứng minh tương tựdẫn đến mâu thuẫn.
Vậy a = b ⇒∆ABC cân tại C
(ĐPCM)
Bài 12: Cho tam giác ABC nhọn. Chứng minh rằng:
a) cot A + cot B + cot C = AB2 + BC2 + CA2
4 · SABC
.
b) AB2 + BC2 + CA2 ≥4
√
3 · SABC.
Lời giải:
9

<!-- Trang 10 -->
Câu lạc bộToán Học Muôn Màu
a)
Ta có công thức: cot A = cos A
sin A .
Theo định lý hàm sốcosin (Bài 2a): cos A = b2 + c2 −a2
2bc
.
Theo công thức diện tích (Bài 3): SABC = 1
2bc sin A ⇒sin A = 2SABC
bc
.
⇒cot A =
b2+c2−a2
2bc
2SABC
bc
= b2 + c2 −a2
4SABC
.
Tương tự: cot B = a2 + c2 −b2
4SABC
,
cot C = a2 + b2 −c2
4SABC
.
Cộng ba đẳng thức trên theo vế:
cot A + cot B + cot C = a2 + b2 + c2
4SABC
= AB2 + BC2 + CA2
4 · SABC
(ĐPCM)
b)
Ta có cot A · cot B + cot B · cot C + cot C · cot A = 1. (chứng minh ởcâu 11b phiếu HệThức
Luọng 1)
Áp dụng bất đẳng thức đại số(x+y+z)2 ≥3(xy+yz+zx) cho x = cot A, y = cot B, z = cot C:
(cot A + cot B + cot C)2 ≥3(cot A · cot B + cot B · cot C + cot C · cot A) = 3 · 1 = 3.
Vì tam giác ABC nhọn nên cot A, cot B, cot C > 0 ⇒cot A + cot B + cot C ≥
√
3.
Kết hợp với kết quảởcâu a):
AB2 + BC2 + CA2
4 · SABC
= cot A + cot B + cot C ≥
√
3
⇒AB2 + BC2 + CA2 ≥4
√
3 · SABC
(ĐPCM)
Đẳng thức xảy ra ⇐⇒cot A = cot B = cot C ⇐⇒
bA = bB = bC = 60◦⇐⇒∆ABC đều
(AB = BC = CA).
10