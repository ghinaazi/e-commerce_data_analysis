import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="E-Commerce Sales Dashboard", page_icon="🛒", layout="wide")

st.title("E-Commerce Sales & Shipping Dashboard")

# Load data
st.sidebar.header("Pengaturan Data")
uploaded_file = st.sidebar.file_uploader("Upload df_analysis.csv", type=["csv"])

@st.cache_data
def load_data(file):
    data = pd.read_csv(file)
    data["order_purchase_timestamp"] = pd.to_datetime(
        data["order_purchase_timestamp"], errors="coerce"
    )
    return data

try:
    df = load_data(uploaded_file) if uploaded_file is not None else load_data("df_analysis.csv")
except Exception:
    st.error(
        "File df_analysis.csv belum ditemukan. Letakkan file CSV di folder yang sama "
        "dengan streamlit_dashboard.py, atau upload melalui sidebar."
    )
    st.stop()

required_columns = [
    "order_id", "order_item_id", "product_id", "order_status",
    "order_purchase_timestamp", "price", "freight_value",
    "product_category_name_english"
]
missing_columns = [col for col in required_columns if col not in df.columns]
if missing_columns:
    st.error(f"Kolom berikut tidak ditemukan dalam CSV: {', '.join(missing_columns)}")
    st.stop()

df["price"] = pd.to_numeric(df["price"], errors="coerce")
df["freight_value"] = pd.to_numeric(df["freight_value"], errors="coerce")
df["product_category_name_english"] = (
    df["product_category_name_english"].fillna("unknown").astype(str)
)
df["shipping_ratio_calc"] = (
    df["freight_value"].div(df["price"]).mul(100).where(df["price"] > 0)
)
df["year"] = df["order_purchase_timestamp"].dt.year

# Sidebar filters
st.sidebar.header("Filter Dashboard")
statuses = sorted(df["order_status"].dropna().unique().tolist())
default_status = ["delivered"] if "delivered" in statuses else statuses
selected_status = st.sidebar.multiselect("Status pesanan", statuses, default=default_status)

valid_dates = df["order_purchase_timestamp"].dropna()
if valid_dates.empty:
    st.error("Kolom tanggal tidak memiliki tanggal yang valid.")
    st.stop()

min_date, max_date = valid_dates.min().date(), valid_dates.max().date()
date_range = st.sidebar.date_input(
    "Rentang tanggal (untuk analisis rasio pengiriman)",
    value=(min_date, max_date), min_value=min_date, max_value=max_date
)
if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date, end_date = min_date, max_date

categories = sorted(df["product_category_name_english"].unique().tolist())
selected_categories = st.sidebar.multiselect("Kategori produk", categories, default=[])

base = df[df["order_status"].isin(selected_status)].copy()
if selected_categories:
    base = base[base["product_category_name_english"].isin(selected_categories)]

# Overview
total_orders = base["order_id"].nunique()
total_items = len(base)
total_sales = base.loc[base["price"] >= 0, "price"].sum()
avg_shipping_ratio = base["shipping_ratio_calc"].mean()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Pesanan", f"{total_orders:,.0f}")
c2.metric("Total Item", f"{total_items:,.0f}")
c3.metric("Total Nilai Produk", f"{total_sales:,.2f}")
c4.metric("Rata-rata Rasio Pengiriman", f"{avg_shipping_ratio:,.2f}%")

tab1, tab2 = st.tabs(["1. Shipping Cost Ratio", "2. Kontribusi Penjualan"])

# Question 1: shipping ratio threshold 50%
with tab1:
    st.subheader("Kategori dengan rata-rata rasio biaya pengiriman di atas 50%")
    q1 = base[
        base["order_purchase_timestamp"].dt.date.between(start_date, end_date)
        & base["price"].gt(0)
        & base["shipping_ratio_calc"].notna()
    ].copy()

    if q1.empty:
        st.warning("Tidak ada data yang sesuai dengan filter yang dipilih.")
    else:
        ratio_by_category = (
            q1.groupby("product_category_name_english", as_index=False)
            .agg(
                average_shipping_ratio=("shipping_ratio_calc", "mean"),
                total_items=("order_item_id", "count"),
                average_price=("price", "mean"),
                average_freight=("freight_value", "mean")
            )
            .sort_values("average_shipping_ratio", ascending=False)
        )
        ratio_by_category["status"] = ratio_by_category["average_shipping_ratio"].apply(
            lambda x: "Di atas 50%" if x > 50 else "50% atau kurang"
        )
        above_50 = ratio_by_category[ratio_by_category["average_shipping_ratio"] > 50]

        m1, m2, m3 = st.columns(3)
        m1.metric("Kategori di atas 50%", f"{len(above_50)}")
        m2.metric("Jumlah kategori dianalisis", f"{len(ratio_by_category)}")
        m3.metric("Rata-rata rasio seluruh item", f"{q1['shipping_ratio_calc'].mean():.2f}%")

        fig1 = px.bar(
            ratio_by_category.sort_values("average_shipping_ratio"),
            x="average_shipping_ratio", y="product_category_name_english",
            orientation="h", color="status",
            color_discrete_map={"Di atas 50%": "#E76F51", "50% atau kurang": "#2A9D8F"},
            labels={
                "average_shipping_ratio": "Rata-rata rasio biaya pengiriman (%)",
                "product_category_name_english": "Kategori produk",
                "status": "Keterangan"
            },
            title="Rata-rata rasio biaya pengiriman per kategori"
        )
        fig1.add_vline(x=50, line_dash="dash", line_color="black",
                       annotation_text="Ambang 50%")
        fig1.update_layout(height=max(500, len(ratio_by_category) * 22))
        st.plotly_chart(fig1, use_container_width=True)

        st.markdown("**Kategori dengan rata-rata rasio di atas 50%**")
        st.dataframe(
            above_50.sort_values("average_shipping_ratio", ascending=False).style.format({
                "average_shipping_ratio": "{:.2f}%",
                "average_price": "{:,.2f}",
                "average_freight": "{:,.2f}"
            }),
            use_container_width=True, hide_index=True
        )
        st.caption(
            "Rasio dihitung per item: freight_value / price × 100%, kemudian dirata-ratakan "
            "per kategori. Item dengan price = 0 atau negatif tidak diikutkan."
        )

# Question 2: Pareto over all available years
with tab2:
    st.subheader("Kontribusi kategori produk terhadap total nilai penjualan")
    q2 = base[base["price"].notna() & base["price"].ge(0)].copy()

    if q2.empty:
        st.warning("Tidak ada data yang sesuai dengan filter status/kategori yang dipilih.")
    else:
        sales_by_category = (
            q2.groupby("product_category_name_english", as_index=False)
            .agg(total_sales=("price", "sum"), total_items=("order_item_id", "count"))
            .sort_values("total_sales", ascending=False)
        )
        total_sales_all = sales_by_category["total_sales"].sum()
        sales_by_category["contribution_pct"] = (
            sales_by_category["total_sales"] / total_sales_all * 100
        )
        sales_by_category["cumulative_pct"] = sales_by_category["contribution_pct"].cumsum()
        sales_by_category["included_in_80"] = (
            sales_by_category["cumulative_pct"].shift(fill_value=0) < 80
        )
        categories_to_80 = sales_by_category[sales_by_category["included_in_80"]]

        c1, c2 = st.columns(2)
        c1.metric("Kategori hingga mencapai 80%", f"{len(categories_to_80)}")
        c2.metric(
            "Kontribusi kumulatif kategori terpilih",
            f"{categories_to_80['contribution_pct'].sum():.2f}%"
        )

        fig2 = px.bar(
            sales_by_category, x="product_category_name_english", y="total_sales",
            title="Total nilai penjualan per kategori produk (seluruh periode)",
            labels={
                "product_category_name_english": "Kategori produk",
                "total_sales": "Total nilai penjualan"
            },
            hover_data=["contribution_pct", "cumulative_pct"]
        )
        fig2.update_layout(xaxis_tickangle=-60)
        st.plotly_chart(fig2, use_container_width=True)

        pareto = px.line(
            sales_by_category, x="product_category_name_english",
            y="cumulative_pct", markers=True,
            title="Analisis Pareto kontribusi penjualan kategori produk (seluruh periode)",
            labels={
                "product_category_name_english": "Kategori produk",
                "cumulative_pct": "Kontribusi kumulatif (%)"
            }
        )
        pareto.add_hline(y=80, line_dash="dash", line_color="red",
                         annotation_text="Target 80%")
        pareto.update_layout(xaxis_tickangle=-60, yaxis_range=[0, 105])
        st.plotly_chart(pareto, use_container_width=True)

        st.markdown("**Kategori yang membentuk sekitar 80% nilai penjualan**")
        st.dataframe(
            categories_to_80[[
                "product_category_name_english", "total_sales", "total_items",
                "contribution_pct", "cumulative_pct"
            ]].style.format({
                "total_sales": "{:,.2f}",
                "contribution_pct": "{:.2f}%",
                "cumulative_pct": "{:.2f}%"
            }),
            use_container_width=True, hide_index=True
        )
        st.caption(
            "Kategori diurutkan dari nilai penjualan terbesar.")