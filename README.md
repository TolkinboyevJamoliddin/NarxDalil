# NarxDalil

O‘zbekistondagi xaridorlar uchun narx solishtirish va chegirmalarni tekshirish ilovasi. Sotuvchi esa tannarx, komissiya va raqiblar taklifidan kelib chiqib sotuv narxini hisoblashi mumkin.

Masalan, quloqchin 300 000 so‘mdan 225 000 so‘mga tushsa, e’londagi chegirma 25% bo‘ladi. NarxDalil shu variantning tarixini ko‘rsatadi. Sotuvchining 30 kunlik yozuvlari mavjud bo‘lsa, eski narxni uning shu davrdagi eng past narxi bilan ham solishtiradi.

## Ishga tushirish

Python 3.9 yoki yangiroq versiya kerak. Ilova Python standart kutubxonasi va SQLite bilan ishlaydi.

```sh
git clone https://github.com/TolkinboyevJamoliddin/NarxDalil.git
cd NarxDalil
python app.py --open
```

Windows’da repozitoriyni yuklab olib, `BOSHLASH.cmd` faylini ochish ham mumkin. Birinchi sinov uchun **Chegirmani tekshirish** sahifasidagi Redmi Buds 6 Play misolini tanlang.

## Ma’lumotlar va imkoniyatlar

- **Katalog** 12 platformani qamrab oladi. Boshlang‘ich to‘plamda 334 ta variant bor. Shulardan 238 tasi uchun jami 17 652 ta kunlik bozor narxi saqlangan. Takliflar manba havolasi bilan ko‘rsatiladi.
- **Narx prognozi** oxirgi kuzatuv sanasidan keyingi 1 va 7 kun uchun taxminiy oraliq beradi. Arxivdagi ma’lumot bilan hisoblangan prognozning sanasi ko‘rsatiladi.
- **Avto narx** yetarli yangi takliflar mavjud bo‘lganda sotuvchi belgilagan xarajatlar va limitlar asosida narx hisoblaydi. Natijani CSV shaklida olish mumkin. Uzum Market uchun narx yuborish moduli sotuvchi API kalitini talab qiladi.
- **Maslahatchi** yetkazilmagan buyurtma, takroriy to‘lov va tovar nuqsoni bo‘yicha o‘zbekcha, ruscha va inglizcha manbali javob beradi.

Yangi narx kuzatuvlari CSV orqali yuklanadi. Bozor arxiviga asoslangan aksiya signali simulyatsiyada o‘qitilgan modeldan chiqadi. Muayyan sotuvchining chegirmasini tekshirishda uning o‘z narx tarixi muhim.

## Tekshiruv

```sh
python TEKSHIRISH.py
```

Sinovlar vaqtinchalik SQLite bazasi va mahalliy HTTP serverida qidiruv, chegirma tahlili, import, prognoz, narx eksporti va maslahatchi javoblarini tekshiradi.

[Foydalanish va import qo‘llanmasi](BOSHLASH.txt) · [Dataset manbalari](data/MANBALAR.txt)
