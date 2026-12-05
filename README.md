# NarxDalil

A price comparison tool for shoppers and sellers in Uzbekistan. If earbuds drop from 300,000 to 225,000 UZS, the advertised discount is 25%. NarxDalil helps answer a second question: how does that offer compare with earlier prices for the same product?

## Try a discount check

You need Python 3.9 or later. The app uses SQLite and the Python standard library.

```sh
git clone https://github.com/TolkinboyevJamoliddin/NarxDalil.git
cd NarxDalil
python app.py --open
```

On Windows, you can also open `BOSHLASH.cmd`. Choose **Chegirmani tekshirish** (check a discount) and select the Redmi Buds 6 Play example. When a listing has a full 30 days of records, the app compares the advertised old price with the lowest price from that seller during that period.

## Explore the data

- Search 334 product variants across 12 platforms. The starter data includes 17,652 daily market prices for 238 variants. Check the source and date when comparing offers.
- View estimated price ranges for one and seven days after the last observation. A forecast based on old data uses the date of that data.
- Import new offers from CSV. Sellers can use costs, commission and recent competitor prices to choose a selling price and export it to CSV. Sending a price to Uzum Market requires a seller API key.
- Ask the shopping assistant about a late delivery, a double charge or a faulty item. It gives source links and supports Uzbek, Russian and English.

The market discount model uses simulated training data. To check a specific seller's claim, use that seller's price history.

## Check the app

Run `python TEKSHIRISH.py` to check search, discounts, imports, forecasts, price exports and assistant replies using a temporary database and a local server.

[CSV and pricing guide](BOSHLASH.txt) · [Data sources](data/MANBALAR.txt)
