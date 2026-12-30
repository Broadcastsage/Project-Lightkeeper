# Vendor exchanges

The currency exchange and Pandora recordings show purchases of one, three and five units.
The success reply repeats the shop, goods and quantity followed by true and zero.
Weekly, monthly, seasonal and lifetime counters count units purchased. The shop test
checks those counters across a reload, the payment and reward quantities, and refusal
of a further purchase at the monthly limit. It uses local vendor tables and simulated
payments. It does not assume that repeated frames are separate purchases.

## Weekly gift

The loot recording shows one free ShopCenter purchase of product 3000. The server
checks the price, weekly limit and contents in ShopProductData before granting
ten Lumia Leaves. It sends the weekly record and wallet update before the purchase
result and receipt. A full wallet leaves the gift unclaimed. The claim resets
on Monday at 04:00 server time. Run Prepare again if the product table is missing.
Other ShopCenter offers, including paid purchases, remain unsupported.
