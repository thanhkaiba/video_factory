from app.dreamina_pack import read_number, spoken_vi


def test_years_and_small_numbers():
    assert read_number(1991) == "một nghìn chín trăm chín mươi mốt"
    assert read_number(2005) == "hai nghìn không trăm linh năm"
    assert read_number(15) == "mười lăm"
    assert read_number(21) == "hai mươi mốt"
    assert read_number(105) == "một trăm linh năm"
    assert read_number(2000000) == "hai triệu"


def test_spoken_line_spells_digits():
    assert spoken_vi("Chiều chủ nhật năm 1991, quán lá đầu làng Rơm.") == \
        "Chiều chủ nhật năm một nghìn chín trăm chín mươi mốt, quán lá đầu làng Rơm."
