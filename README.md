# Unciv Restyle

## Trước / sau

![Bản đồ](docs/preview_map.jpg)

![Unit](docs/preview_units.jpg)

![Tài nguyên](docs/preview_resources.jpg)

Tạo lại ảnh bằng: `python scripts/make_preview.py work/out_full4`


Restyle sprites của Unciv (tileset HexaRealm + unitset AbsoluteUnits) bằng Nano Banana 2.1 trên Magnific.

Magnific: project "Unciv Restyle", Space "Unciv Sprite Restyle"
https://www.magnific.com/app/spaces/a348a599-93b7-47bd-b587-6cd24cdde0a1

## Trạng thái hiện tại

Style đã chốt: A (vẽ tay, theo `refs/style_ref.jpg`). Có 37 sheet 4×4 (`work/sheets/a_NN.png`, manifest `a.json`), mỗi sheet có sẵn hàng node trên Space: `a_NN` → `R a_NN` → `noBG a_NN`.
Sau khi chạy xong: tải ảnh RAW của node `R a_NN` (không dùng output noBG) về `work/restyled/A_raw/a_NN.png`, rồi chạy
`python scripts/sheets.py unpack a work/restyled/A_raw D:/GAMES/Unciv/mods/PaintedHex/Images --keep-alpha --key --scale=4`
`--scale=4` xuất ảnh to gấp 4 lần kích thước gốc. Unciv tự co ảnh tile theo ô lục giác, nên ảnh vẫn hiện đúng kích thước mà nét hơn.
`--key` tách nền magenta bằng phép tách màu: bóng và hiệu ứng bán trong suốt thành màu trung tính, không bị tím.
Node noBG của Magnific làm bóng thành mảng tím đục, nên không dùng output đó.

Sông và Edges (bãi biển, bờ hồ, mép đại dương) không dùng AI, vì đó là những nét chỉ 1–3px mà AI vẽ sẽ lệch vị trí.
Sông được tạo tự động ở cuối bước unpack. Sau bước unpack chạy thêm `python scripts/sheets.py edges work/out_full4 2` và `python scripts/sheets.py translucent a work/out_full4 4` (179 sprite bán trong suốt: phóng to mượt, Flood plains dùng chất liệu cỏ, lớp màu phe unit để trống). Edges: mỗi pixel gốc được đổ chất liệu của ô Desert / Coast / Lakes / Ocean đã vẽ lại.

Đóng gói sẵn atlas để game không phải đóng gói lại lúc khởi động (Android bắt buộc phải có atlas):
- PC (4×): `python scripts/sheets.py unpack a work/restyled/A_raw work/out_full4 --keep-alpha --key --scale=4` rồi `bash scripts/pack_atlas.sh work/out_full4 D:/GAMES/Unciv/mods/PaintedHex`
- Android (2×): dùng `--scale=2`, đóng gói vào `dist/PaintedHex-android`, chép thư mục đó thành `mods/PaintedHex` trên máy Android.

## Quy trình

1. `python scripts/extract.py` - tách mọi region trong các atlas của `Unciv.jar` ra `work/extracted/`
2. `python scripts/sheets.py pack <prefix> <tên> 128` - gộp sprite thành sheet 1024 (lưới 8x8, nền #FF00FF) trong `work/sheets/`.
   Sprite trùng lặp chỉ restyle 1 lần. Sprite bán trong suốt (sương mù, lớp màu phe của unit) bị bỏ qua.
3. Trên Space: chạy STYLE TEST, chọn style, dán vào CHOSEN STYLE, chạy PRODUCTION.
4. Tải các output noBG về `work/restyled/`, đặt đúng tên `hexa_tiles_NN.png` / `units_NN.png`.
5. Tách sheet trở lại thành sprite:
   - `python scripts/sheets.py unpack hexa_tiles work/restyled D:/GAMES/Unciv/mods/<Mod>/Images --keep-alpha`
   - `python scripts/sheets.py unpack units work/restyled D:/GAMES/Unciv/mods/<Mod>/Images`
6. Bật mod là mod hình ảnh. Unciv bản PC tự pack thư mục `Images` thành atlas. Sau đó chép cả mod (kèm atlas đã pack) sang Android.
