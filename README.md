# SmartStock AI

**KLWIC Business Analytics Hackathon**  
Theme: Empowering MSMEs through Data-Driven Intelligence

## Basic Details

**Team Name:** Black&White

**Team Members:**
- Shreya - Adi Shankara Institute of Engineering and Technology
- Aswani - Adi Shankara Institute of Engineering and Technology
- Sivakami - Adi Shankara Institute of Engineering and Technology
- Akshara - Adi Shankara Institute of Engineering and Technology

**GitHub Repository:** https://github.com/sssivakami875-source/Black-White

**Hosted Project Link (if available):** Not yet deployed publicly — runs locally (Streamlit: `http://localhost:8501`, React UI: `http://localhost:5173`). To deploy free in one click, connect this repo on [Streamlit Community Cloud](https://share.streamlit.io) with main file `app.py`.

## Project Description
SmartStock AI is a local business intelligence app for small shops. It analyses sales, customers, suppliers and stock, forecasts demand, and recommends what to buy first with limited cash.

## Problem Statement
Many small shops cannot afford to restock everything at once. Buying by intuition can leave fast-selling items out of stock while cash stays tied up in slow-moving goods.

## Proposed Solution
The owner uploads CSV files or enters bills manually, then enters a cash budget. SmartStock AI identifies urgent and slow-moving items and recommends what to buy now and what can wait, linking analysis to a purchase decision.

## Key Features
- **Smart Purchase Planner:** budget-based buying plan, stuck-cash recovery and draft supplier order
- **Overview and Sales:** key figures, trends, best and least sellers
- **Customer & Basket BI:** repeat rate, RFM segments, churn-risk estimates, retention and product pairs
- **Supplier Analytics:** spend, fill rate and purchase order history
- **Forecast:** 7-day forecast, plus an advanced model comparison
- **Inventory:** days of cover, stockout risk, slow-moving items and reorder quantities
- **Recommendations:** rule-based priority actions
- **Ask SmartStock:** rule-based question and answer assistant
- **Data Management:** CSV upload, validation, templates and manual bill entry

## Technical Details
- **Languages:** Python
- **Frameworks and Libraries:** Streamlit, Pandas, NumPy, Plotly, scikit-learn
- **Database and Tools:** CSV datasets, Antigravity (AI coding assistant)

### System Architecture
```
CSV files / Manual bill entry
  -> Validation -> Analytics and Forecasting -> Inventory Rules
  -> Recommendations and Purchase Planner -> Streamlit Dashboard
```

## Data Analytics and AI
- **Dataset:** Simulated data for 90 days (30 Sep to 28 Dec 2026), with 794 bills, 12 products, 4 suppliers and 40 anonymous customers. Four datasets: Sales Transactions, Customer Master, Product & Inventory Master and Supplier Purchases. The older 6-column sales CSV is also supported.
- **Data Analysis:** Records are validated, connected and summarised by product, day, customer, basket and supplier.
- **AI and Forecasting:** The standard forecast averages the same weekday over the last 4 weeks and is checked on 7 hidden days. The Advanced Forecast compares a 7-day moving average, the weekday average and Ridge regression using rolling backtests, then reports error on a separate final 7 days. It also estimates a demand range and stockout chance.
- **Insights and Recommendations:** In the sample data, Aashirvaad Atta has 1.3 days of stock against a 2-day lead time. Atta and Tata Salt are often bought together. Recommendations and the chatbot follow fixed rules. No language model is used.

### Purchase Planner Example
With Rs 10,000 available and Rs 14,794.90 needed, the planner suggests 46 Atta and 3 Milk, spending Rs 9,987.22 and leaving Rs 12.78. Urgent lead-time gaps are covered first, then remaining needs by lowest days of cover.

## Business Impact
SmartStock AI can help owners prioritise spending, spot stock risks and avoid overbuying. It runs locally without paid APIs. These benefits have not yet been measured in a real business.

**Limitations:** Forecasts and churn risk are estimates. The purchase plan is rule-based and does not guarantee the best profit. It needs recorded purchase costs, so products without them are flagged and excluded. Testing with real shop data is the next step.

## Installation and Setup

Developed with Python 3.14. Run these commands inside the project folder (Windows).

### Installation
```bash
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Run (Streamlit App)
```bash
.\.venv\Scripts\streamlit.exe run app.py
```

Open **http://localhost:8501**. Use the **Data Management** page to upload your own files or download templates.

### Run (React + Tailwind UI Prototype in `ui/`)
```bash
cd ui
npm install
npm run dev
```

Open **http://localhost:5174/**.

## Screenshots
<img width="1920" height="1080" alt="Screenshot 2026-12-29 144137" src="https://github.com/user-attachments/assets/777163a1-d71b-44f6-8a82-769ac260353b" />
<img width="1920" height="1080" alt="Screenshot 2026-12-29 144149" src="https://github.com/user-attachments/assets/42dad151-8f2a-4b2d-b02e-5354f5fade26" />
<img width="1920" height="1080" alt="Screenshot 2026-12-29 144201" src="https://github.com/user-attachments/assets/e47b7e9d-1707-4347-8e8e-9a7193ccd7fa" />
<img width="1920" height="1080" alt="Screenshot 2026-12-29 144210" src="https://github.com/user-attachments/assets/051c9a38-b543-41e0-bc15-bb7bab7c7c7c" />
<img width="1920" height="1080" alt="Screenshot 2026-12-29 144220" src="https://github.com/user-attachments/assets/ed99cffd-a1d5-4808-9356-953734a52a6e" />
<img width="1920" height="1080" alt="Screenshot 2026-12-29 144231" src="https://github.com/user-attachments/assets/f0aec84d-5b9d-4208-aa82-44b646d60dc6" />


## Project Demo
Live demo at the hackathon.

## Team Contributions
- Shreya: Application structure, integration and dashboard
- Aswani: Dataset, data cleaning and sales analytics
- Sivakami: Demand forecasting and inventory intelligence
- Akshara: Recommendations, testing and presentation

---
Built at the KLWIC Business Analytics Hackathon.
