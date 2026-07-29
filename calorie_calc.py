AKTIVITAS_MULTIPLIER = {
    "sedentary": 1.2,       # jarang olahraga, kerja duduk
    "ringan": 1.375,        # olahraga ringan 1-3 hari/minggu
    "sedang": 1.55,         # olahraga sedang 3-5 hari/minggu
    "berat": 1.725,         # olahraga berat 6-7 hari/minggu
    "sangat_berat": 1.9,    # atlet / kerja fisik berat
}

AKTIVITAS_LABEL = {
    "sedentary": "Jarang olahraga (kerja duduk/rebahan)",
    "ringan": "Olahraga ringan 1-3 hari/minggu",
    "sedang": "Olahraga sedang 3-5 hari/minggu",
    "berat": "Olahraga berat 6-7 hari/minggu",
    "sangat_berat": "Atlet / aktivitas fisik sangat berat",
}


def hitung_bmr(berat_kg, tinggi_cm, umur, gender):
    """Mifflin-St Jeor Equation"""
    if gender == "L":
        return (10 * berat_kg) + (6.25 * tinggi_cm) - (5 * umur) + 5
    else:
        return (10 * berat_kg) + (6.25 * tinggi_cm) - (5 * umur) - 161


def hitung_tdee(berat_kg, tinggi_cm, umur, gender, aktivitas):
    bmr = hitung_bmr(berat_kg, tinggi_cm, umur, gender)
    multiplier = AKTIVITAS_MULTIPLIER.get(aktivitas, 1.2)
    return round(bmr * multiplier)


def hitung_target_kalori(tdee, target, laju_kg_per_minggu=0.5):
    """
    1 kg lemak ~ 7700 kkal.
    Defisit/surplus harian = (laju_kg_per_minggu * 7700) / 7
    """
    penyesuaian = round((laju_kg_per_minggu * 7700) / 7)

    if target == "defisit":
        return tdee - penyesuaian
    elif target == "bulking":
        return tdee + penyesuaian
    else:  # maintenance
        return tdee


def estimasi_waktu_capai_target(berat_sekarang, berat_target, laju_kg_per_minggu=0.5):
    selisih = abs(berat_sekarang - berat_target)
    if laju_kg_per_minggu <= 0:
        return None
    minggu = selisih / laju_kg_per_minggu
    return round(minggu, 1)
