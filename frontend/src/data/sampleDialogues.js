/**
 * Bundled sample dialogues (shared with backend tests in data/sample_dialogues).
 * Imported directly from the repository data folder — no network, no duplication.
 */
import noiKhoaDauDaLau from "../../../data/sample_dialogues/noi_khoa_dau_da_day.json";
import nhiKhoaSotHo from "../../../data/sample_dialogues/nhi_khoa_sot_ho.json";
import noiKhoaDiUngPenicillin from "../../../data/sample_dialogues/noi_khoa_di_ung_penicillin.json";

export const SAMPLE_DIALOGUES = [
  {
    id: noiKhoaDauDaLau.dialogue_id,
    title: "Nội khoa • Đau đầu – tăng huyết áp",
    description: noiKhoaDauDaLau.description,
    suggested_template_id: noiKhoaDauDaLau.suggested_template_id,
    utterances: noiKhoaDauDaLau.utterances,
  },
  {
    id: nhiKhoaSotHo.dialogue_id,
    title: "Nhi khoa • Sốt, ho có đờm",
    description: nhiKhoaSotHo.description,
    suggested_template_id: nhiKhoaSotHo.suggested_template_id,
    utterances: nhiKhoaSotHo.utterances,
  },
  {
    id: noiKhoaDiUngPenicillin.dialogue_id,
    title: "Nội khoa • Dị ứng penicillin + suy thận",
    description: noiKhoaDiUngPenicillin.description,
    suggested_template_id: noiKhoaDiUngPenicillin.suggested_template_id,
    utterances: noiKhoaDiUngPenicillin.utterances,
  },
];
