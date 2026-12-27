# Cẩm Nang Vẽ Hình Học Phẳng Chuẩn SGK Việt Nam bằng `tkz-euclide`

Mục tiêu: Hình vẽ vector sắc nét 100%, chính xác tuyệt đối về mặt hình học (vuông góc thật, tiếp xúc thật, đồng quy thật) và **không bao giờ có nhãn chữ đè lên đường thẳng/đường tròn**.

---

## 1. Quy tắc Vàng khi chọn tọa độ gốc

1. **Tam giác nhọn không đặc biệt** (rất hay gặp ở bài đường tròn ngoại tiếp, ba đường cao):
   - Luôn chọn đáy $BC$ nằm ngang, đỉnh $A$ lệch sang trái một chút để đường cao $AH$, trung tuyến $AM$, đường kính $AK$ và tâm $O$ **tách rời nhau rõ ràng**!
   - Bộ tọa độ chuẩn đẹp nhất:
     ```latex
     \tkzDefPoint(0,0){B}
     \tkzDefPoint(6,0){C}
     \tkzDefPoint(1.85,4.35){A}
     ```
2. **Đường tròn $(O; R)$ và điểm $A$ nằm ngoài đường tròn kẻ 2 tiếp tuyến $AB, AC$:**
   - Đặt tâm $O(0,0)$, bán kính $R = 2.4$ hoặc $2.5$, điểm $A(-5.2, 0)$ nằm bên trái trên phương ngang (hoặc $A(5.2, 0)$ bên phải) để hình cân đối cực đẹp:
     ```latex
     \tkzDefPoint(0,0){O}
     \tkzDefPoint(-5.2,0){A}
     \tkzDefPoint(2.3,0){Rpoint}
     % Dựng tiếp tuyến từ A tới (O, Rpoint)
     \tkzDefTangent[from = A](O,Rpoint) \tkzGetPoints{B}{C}
     ```
     *(Kiểm tra xem $B$ ở trên hay dưới trục hoành, nếu đề yêu cầu cát tuyến $ADE$ nằm giữa tia $AO$ và $AB$ thì lấy điểm $D$ trên cung nhỏ $BC$ lệch phía $B$ bằng góc cực `\tkzDefShiftPoint[O](142:2.3){D}` rồi lấy giao thứ hai của đường thẳng $AD$ với đường tròn!)*

---

## 2. Các phép dựng hình chuẩn trong `tkz-euclide` (bản mới >= 4.x / 5.x)

> **CẢNH BÁO TƯƠNG THÍCH PHIÊN BẢN `tkz-euclide` MỚI (MiKTeX 24/25+):**
> Trong `tkz-euclide` hiện đại (v4.x / v5.x):
> - **KHÔNG dùng** `\tkzClip` tùy tiện làm mất nhãn chữ ngoài khung.
> - Đường tròn ngoại tiếp tam giác:
>   ```latex
>   \tkzDefCircle[circum](A,B,C) \tkzGetPoint{O}
>   \tkzDrawCircle(O,A)
>   ```
> - Chân đường vuông góc hạ từ $A$ xuống $BC$:
>   ```latex
>   \tkzDefSpcTriangle[orthic](A,B,C){Ha,Hb,Hc} % lấy cả 3 chân đường cao cực gọn!
>   % Hoặc chiếu 1 điểm:
>   \tkzDefPointBy[projection=onto B--C](A) \tkzGetPoint{H}
>   ```
> - Trung điểm đoạn thẳng:
>   ```latex
>   \tkzDefMidPoint(B,C) \tkzGetPoint{M}
>   ```
> - Giao điểm của hai đường thẳng $AB$ và $CD$:
>   ```latex
>   \tkzInterLL(A,B)(C,D) \tkzGetPoint{I}
>   ```
> - Giao điểm của đường thẳng $d$ (qua $A, D$) và đường tròn tâm $O$ đi qua $B$:
>   ```latex
>   \tkzInterLC(A,D)(O,B) \tkzGetPoints{E1}{E2}
>   ```
>   *(Lưu ý: Nếu $D$ đã nằm trên đường tròn $(O,B)$, có thể dùng phép đối xứng tâm hoặc chiếu vuông góc từ $O$ xuống $AD$ lấy trung điểm $I$ của dây $DE$, sau đó lấy đối xứng của $D$ qua $I$: `\tkzDefPointBy[projection=onto A--D](O) \tkzGetPoint{I}` rồi `\tkzDefPointBy[symmetry=center I](D) \tkzGetPoint{E}` — cách này **100% lấy đúng điểm giao thứ hai $E$** không bao giờ nhầm thứ tự `E1`/`E2`!)*
> - Tiếp tuyến từ điểm $A$ nằm ngoài đường tròn tâm $O$ đi qua $T_0$:
>   ```latex
>   % Cách an toàn tuyệt đối trên mọi phiên bản tkz-euclide:
>   % Tiếp điểm của tiếp tuyến từ A(-d, 0) tới (O) chính là giao của đường tròn đường kính AO với (O)!
>   % Khi A nằm bên trái O, \tkzInterCC(M_AO,O)(O,Rpoint) trả về điểm thứ nhất ở TRÊN (B), điểm thứ hai ở DƯỚI (C):
>   \tkzDefMidPoint(A,O) \tkzGetPoint{M_AO}
>   \tkzInterCC(M_AO,O)(O,Rpoint) \tkzGetPoints{B}{C}
>   ```
>   **MẸO VÀNG:** Dùng giao hai đường tròn `\tkzInterCC(M_AO,O)(O,Rpoint) \tkzGetPoints{B}{C}` để dựng hai tiếp điểm $B$ (trên), $C$ (dưới) từ $A$ tới $(O)$ **không bao giờ lỗi cú pháp giữa các đời `tkz-euclide` v3/v4/v5**! Ký hiệu tam giác đồng dạng dùng macro `\dongdang` trong `phieu_dap_an_header.tex`.

---

## 3. Kích thước Hình To Rõ (8–9.5 cm), Nét Liền & Đặt Nhãn Tự Động (`geometry_layout.py`)

> **3 LUẬT BẤT DI BẤT DỊCH:**
> 1. **Hình phải to rõ:** Bề ngang thực tế của hình sau khi nhân `scale` phải đạt **8.0 cm – 9.8 cm** (chiều cao 5.5 cm – 8.2 cm), không bao giờ vẽ hình bé 4–5 cm.
> 2. **Tuyệt đối cấm nét đứt:** Không dùng `dashed` hay `dotted`. Đường phụ và đường tròn phụ vẽ bằng nét liền màu `AuxBlue` hoặc `AuxGreen`. Không vẽ thừa các bán kính phụ không cần thiết.
> 3. **Dùng `scripts/geometry_layout.py` để tính `scale` và góc đặt nhãn không đè nét:** Luôn dùng style `\node[ptlabel] at ($(A)+(goc:dist)$) {$A$};` với góc `goc` đã được tối ưu khoảng cách xa mọi đoạn thẳng và đường tròn nhất.

- Ví dụ chuẩn:
  ```latex
  \begin{tikzpicture}[scale=1.15, line join=round, line cap=round]
    \tkzDrawCircle[line width=0.65pt, color=AuxBlue](M_AO,O)
    \tkzDrawCircle[line width=0.9pt, black](O,B)
    \tkzDrawSegments[line width=0.85pt, black](A,B A,C B,C A,O)
    \tkzDrawSegments[line width=0.65pt, color=AuxBlue](O,H O,C)
    \tkzMarkRightAngles[size=0.22, thin](A,B,O A,H,B)
    \tkzDrawPoints[size=3, fill=black](A,B,C,O,H)
    \node[ptlabel] at ($(A)+(180:10pt)$) {$A$};
    \node[ptlabel] at ($(B)+(90:10pt)$) {$B$};
    \node[ptlabel] at ($(C)+(-90:10pt)$) {$C$};
    \node[ptlabel] at ($(O)+(35:10pt)$) {$O$};
    \node[ptlabel] at ($(H)+(45:10pt)$) {$H$};
  \end{tikzpicture}
  ```
- **Quy tắc chống đè chữ:** Luôn đặt nhãn đẩy **ra phía ngoài miền đa giác/đường tròn** tính từ tâm hình. Sau khi xuất PDF $\rightarrow$ PNG, nhìn lại ảnh để tinh chỉnh góc (`above left`, `below right`, hoặc góc số như `[shift={(110:9pt)}]`).
