"""Reproducible synthetic Vietnamese role corpus: 120 scenario groups, 240 dialogs.

No real patient data. Swapped identity twins remain in the same split. Templates
are shared across splits: scores are a synthetic smoke benchmark, not clinical
validation. Run from any cwd: python scripts/generate_role_dataset.py.
"""
from __future__ import annotations
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECIALTIES = {
    "noi_khoa": ["mệt khi đi bộ", "khát nước nhiều", "hay chóng mặt", "ăn kém", "sụt cân", "hay hồi hộp", "nhức đầu buổi sáng", "uể oải sau ăn", "tê đầu ngón tay", "đổ mồ hôi ban đêm"],
    "tim_mach": ["tức ngực khi leo cầu thang", "tim đập nhanh", "phù cổ chân", "hụt hơi khi nằm", "choáng khi đứng dậy", "nặng ngực buổi sáng", "mạch không đều", "mệt khi chạy", "đau bắp chân khi đi", "hồi hộp về đêm"],
    "ho_hap": ["ho khan", "khò khè", "ho có đờm", "khó thở khi vận động", "đau ngực khi ho", "ho về đêm", "thở rít", "nghẹt mũi kèm ho", "khó hít sâu", "mệt sau cơn ho"],
    "tieu_hoa": ["đau vùng trên rốn", "đầy bụng", "ợ chua", "buồn nôn sau ăn", "đi ngoài lỏng", "táo bón", "đau bụng dưới", "ăn nhanh no", "nóng rát thượng vị", "chướng bụng chiều tối"],
    "than_tiet_nieu": ["tiểu buốt", "tiểu nhiều lần", "đau vùng hông lưng", "tiểu đêm", "tiểu khó", "phù mặt buổi sáng", "nước tiểu sẫm", "căng vùng bàng quang", "tiểu rắt", "đau khi đi tiểu"],
    "co_xuong_khop": ["đau đầu gối", "cứng khớp buổi sáng", "đau cổ vai", "đau thắt lưng", "sưng cổ tay", "đau gót chân", "đau khuỷu tay", "tê cánh tay", "đau khi nâng vai", "mỏi cơ sau vận động"],
    "than_kinh": ["đau nửa đầu", "tê bàn chân", "run tay", "chóng mặt khi xoay đầu", "đau lan dọc cánh tay", "mất thăng bằng", "đau đầu khi thiếu ngủ", "giảm tập trung", "co giật mí mắt", "tê vùng mặt"],
    "da_lieu": ["ngứa cẳng tay", "nổi mẩn sau tắm", "bong da bàn tay", "đỏ da mặt", "khô da", "nổi mụn lưng", "ngứa da đầu", "mảng đỏ ở chân", "nứt gót chân", "ban ở cổ"],
    "tai_mui_hong": ["đau họng", "ù tai", "nghẹt mũi", "khàn tiếng", "chảy mũi", "đau tai", "ngứa họng", "giảm ngửi", "nuốt vướng", "hắt hơi nhiều"],
    "mat": ["khô mắt", "nhìn mờ khi đọc", "ngứa mắt", "chảy nước mắt", "đỏ mắt", "cộm mắt", "mỏi mắt khi làm việc", "chói khi ra nắng", "nhìn đôi thoáng qua", "sưng mi mắt"],
    "san_phu_khoa": ["đau bụng kỳ kinh", "kinh không đều", "buồn nôn buổi sáng", "mệt trong thai kỳ", "đau lưng khi mang thai", "căng tức ngực", "khó ngủ khi mang thai", "ngứa vùng kín", "đau vùng chậu", "rong kinh"],
    "tam_than_giac_ngu": ["khó vào giấc", "lo lắng kéo dài", "thức giấc sớm", "khó tập trung khi làm việc", "hay bồn chồn", "mệt sau khi ngủ", "dễ cáu", "căng thẳng khi gặp người lạ", "ngủ chập chờn", "giảm hứng thú"],
}


def generate(output: Path = ROOT / "data" / "role_classifier", seed: int = 2106):
    rng = random.Random(seed)
    splits = {name: [] for name in ("train", "val", "test")}
    for specialty_index, (specialty, symptoms) in enumerate(SPECIALTIES.items()):
        order = list(range(10))
        rng.shuffle(order)
        val_count = 1 + specialty_index % 2
        allocation = {idx: "train" if pos < 7 else "val" if pos < 7 + val_count else "test"
                      for pos, idx in enumerate(order)}
        for i, symptom in enumerate(symptoms):
            group = f"{specialty}_{i:02d}"
            duration = ("hai ngày", "một tuần", "ba tuần", "vài tháng", "từ cuối tuần trước")[i % 5]
            patient = [
                f"Thưa bác sĩ, tôi thấy {symptom} khoảng {duration} rồi.",
                f"Dạ, {symptom} rõ hơn vào cuối ngày, nghỉ thì đỡ một chút.",
                ("Tôi chưa dùng thuốc gì cho lần này." if i % 2 else
                 "Tôi không nhớ tên thuốc đang uống, lát nữa người nhà sẽ mang vỏ thuốc tới."),
                "Tôi cần mang theo giấy tờ gì cho buổi khám sau ạ?",
            ]
            doctor = [
                ("Anh có triệu chứng gì khiến mình phải đến khám hôm nay?" if i % 2 else
                 "Chị mô tả giúp tôi điều khó chịu nhất gần đây nhé."),
                f"Tình trạng {symptom} bắt đầu từ khi nào, có liên quan bữa ăn hay vận động không?",
                "Tôi sẽ khám cho mình trước. Anh chị có dị ứng không, đã dùng thuốc gì rồi?",
                "Tôi cần kiểm tra thêm trước khi kết luận; lần tái khám nhớ mang các kết quả cũ.",
            ]
            # Patient-first and doctor-first, with consecutive turns of BOTH roles.
            sequence = ([("BN", 0), ("BS", 1), ("BS", 2), ("BN", 1), ("BN", 2), ("BN", 3), ("BS", 3)]
                        if i % 2 else
                        [("BS", 0), ("BN", 0), ("BN", 1), ("BS", 1), ("BS", 2), ("BN", 2), ("BS", 3)])
            for swap in (False, True):
                mapping = {"SPEAKER_00": "BN" if swap else "BS", "SPEAKER_01": "BS" if swap else "BN"}
                ids = {role: speaker for speaker, role in mapping.items()}
                utterances = [{"speaker": ids[role], "text": (doctor if role == "BS" else patient)[idx]}
                              for role, idx in sequence]
                splits[allocation[i]].append({"id": group + ("_swap" if swap else "_base"),
                    "group_id": group, "specialty": specialty, "synthetic": True,
                    "utterances": utterances, "mapping": mapping})
    output.mkdir(parents=True, exist_ok=True)
    for name, rows in splits.items():
        rng.shuffle(rows)
        (output / f"{name}.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    manifest = {"seed": seed, "synthetic": True, "groups": 120,
                "split_by": "group_id; identity-swapped twins never cross splits",
                "counts": {key: len(value) for key, value in splits.items()},
                "specialties": list(SPECIALTIES),
                "limitation": "Shared procedural templates; not clinical validation."}
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return splits


if __name__ == "__main__":
    print({name: len(rows) for name, rows in generate().items()})
