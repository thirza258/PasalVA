regulation_type_map = {
    "UUD": "Undang-Undang Dasar",
    "TAP_MPR": "Ketetapan MPR",
    "UU": "Undang-Undang",
    "PERPPU": "Peraturan Pemerintah Pengganti Undang-Undang",
    "PP": "Peraturan Pemerintah",
    "PERPRES": "Peraturan Presiden",
    "KEPPRES": "Keputusan Presiden",
    "INPRES": "Instruksi Presiden",
    "PENPRES": "Penetapan Presiden",
    "PERMEN": "Peraturan Menteri",
    "PERMENKUMHAM": "Peraturan Menteri Hukum dan HAM",
    "PERMENKUM": "Peraturan Menteri Hukum",
    "PERBAN": "Peraturan Badan/Lembaga",
    "PERDA": "Peraturan Daerah",
    "PERDA_PROV": "Peraturan Daerah Provinsi",
    "PERDA_KAB": "Peraturan Daerah Kabupaten/Kota",
    "KEPMEN": "Keputusan Menteri",
    "SE": "Surat Edaran",
    "PERMA": "Peraturan Mahkamah Agung",
    "PBI": "Peraturan Bank Indonesia",
    "UUDRT": "Undang-Undang Darurat",
    "UUDS": "Undang-Undang Dasar Sementara",
    "PMK": "Peraturan Mahkamah Konstitusi",
    "PERKETUA_MK": "Peraturan Ketua Mahkamah Konstitusi",
    "PERSEKJEN_MK": "Peraturan Sekretaris Jenderal MK",
    "POJK": "Peraturan Otoritas Jasa Keuangan",
    "PERGUB": "Peraturan Gubernur",
    "PERBUP": "Peraturan Bupati",
    "PERWALI": "Peraturan Walikota",
    "QANUN": "Qanun",
    "PERDASUS": "Peraturan Daerah Khusus Provinsi Papua",
    "PERDAIS": "Peraturan Daerah Istimewa",
}

reversed_regulation_type_map = {v: k for k, v in regulation_type_map.items()}

STATUS_HUKUM_MAP = {
    "berlaku": "Peraturan masih berlaku (in force)",
    "dicabut": "Peraturan sudah dicabut (revoked)",
    "diubah": "Peraturan sudah diubah (amended)",
}

REVERSED_STATUS_HUKUM_MAP = {
    "IN FORCE": "berlaku",
    "REVOKED": "dicabut",
    "AMENDED": "diubah",
}