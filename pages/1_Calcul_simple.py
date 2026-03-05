import streamlit as st
import pandas as pd
from pathlib import Path

st.set_page_config(page_title="Calcul simple", layout="wide")

REPL_MAP = {
    r"\'ea": "ê", r"\'e9": "é", r"\'e8": "è", r"\'b":  "",
    r"\'ef": "ï", r"\'e7": "ç", r"\'e2": "â", r"\'9c": "œ",
    r"\'e0": "à", r"\'ee": "î",
}

SELECTOR_MAP = {
    "Menuiseries extérieures": "Extérieure",
    "Menuiserie intérieure": "Intérieure",
    "Revêtements de sol": "Sol",
    "Revêtements murs et plafonds": "Murs et plafonds",
    "Charpente - Ossature": "Charpente - Ossature",
    "Maçonnerie - Gros œuvre": "Maçonnerie - Gros œuvre",
    "Plomberie": "Plomberie",
    "Electricité": "Electricité",
    "Chauffage - Ventilation - Climatisation": "Chauffage - Ventilation - Climatisation",
}

CATEGORY_MERGE_MAP = {
    "Revêtements de sol": "Revêtements intérieurs",
    "Revêtements murs et plafonds": "Revêtements intérieurs",
    "Menuiseries extérieures": "Menuiseries",
    "Menuiserie intérieure": "Menuiseries",
    "Charpente - Ossature": "Structure",
    "Maçonnerie - Gros œuvre": "Structure",
    "Plomberie": "Réseaux techniques",
    "Electricité": "Réseaux techniques",
    "Chauffage - Ventilation - Climatisation": "Réseaux techniques",
}

@st.cache_data
def load_df(html_path: str) -> pd.DataFrame:
    tables = pd.read_html(html_path)
    if not tables:
        raise ValueError("No tables found in carbon_data.html")
    df = tables[0].copy()

    df.columns = [
        "Categorie","Sous_categorie","Produit_process","Unite",
        "Type_prestation","Prestation","Emissions_CO2",
    ]

    df = df.iloc[1:].reset_index(drop=True)

    for col in df.columns:
        if df[col].dtype == object:
            s = df[col].astype(str)
            for pat, repl in REPL_MAP.items():
                s = s.str.replace(pat, repl, regex=False)
            df[col] = s

    df["Emissions_CO2"] = pd.to_numeric(df["Emissions_CO2"], errors="coerce")

    df["Categorie_old"] = df["Categorie"]
    df["Selector"] = df["Categorie"].map(SELECTOR_MAP)
    df["Categorie"] = df["Categorie"].replace(CATEGORY_MERGE_MAP)

    return df

HERE = Path(__file__).resolve().parent.parent
df = load_df(str(HERE / "carbon_data.html"))

st.title("Calcul des émissions CO₂")

left, right = st.columns([1, 2])

with left:
    categories = sorted(df["Categorie"].dropna().unique().tolist())
    idx_map = {cat: i + 1 for i, cat in enumerate(categories)}

    cat = st.selectbox(
        "Catégorie",
        options=categories,
        format_func=lambda x: f"{idx_map.get(x, '')}. {x}"
    )
    d1 = df[df["Categorie"] == cat]

    selector_options = sorted([x for x in d1["Selector"].dropna().unique().tolist() if x != ""])
    if len(selector_options) == 0:
        selector = None
        d2 = d1
    else:
        selector = st.selectbox("Sélectionnez", options=selector_options)
        d2 = d1[d1["Selector"] == selector]

    sous_cat = st.selectbox("Sous-catégorie", options=sorted(d2["Sous_categorie"].dropna().unique().tolist()))
    d3 = d2[d2["Sous_categorie"] == sous_cat]

    prod = st.selectbox("Produit / process", options=sorted(d3["Produit_process"].dropna().unique().tolist()))
    d4 = d3[d3["Produit_process"] == prod]

    type_prest = st.selectbox("Type de prestation", options=sorted(d4["Type_prestation"].dropna().unique().tolist()))
    d5 = d4[d4["Type_prestation"] == type_prest]

    # Build Prestation options with CO2 shown in label
    prest_rows = (
        d5[["Prestation", "Emissions_CO2", "Unite"]]
        .dropna(subset=["Prestation", "Emissions_CO2"])
        .drop_duplicates()
    )
    # We assume unit consistent in this filtered scope; if not, we still show each row's unit.
    prest_options = prest_rows["Prestation"].tolist()
    prest_label = {
        r["Prestation"]: f'{r["Prestation"]} ({float(r["Emissions_CO2"]):.2f} kg CO₂ / {r["Unite"]})'
        for _, r in prest_rows.iterrows()
    }

    prest = st.selectbox("Prestation", options=prest_options, format_func=lambda p: prest_label.get(p, p))
    d6 = d5[d5["Prestation"] == prest]

    unit_vals = d6["Unite"].dropna().unique()
    unit = unit_vals[0] if len(unit_vals) else ""
    qty = st.number_input(f"Quantité de matière ({unit})", min_value=0.0, value=1.0, step=1.0)

    calc = st.button("Calculer", type="primary")

with right:
    st.subheader("Valeurs CO₂ par prestation")

    prest_table = (
        d5[["Prestation", "Emissions_CO2", "Unite"]]
        .dropna(subset=["Prestation", "Emissions_CO2"])
        .drop_duplicates()
        .assign(**{
            f"kg CO₂ / {unit}": lambda x: x["Emissions_CO2"].astype(float).round(2),
            "kg CO₂ total": lambda x: (x["Emissions_CO2"].astype(float) * float(qty)).round(2),
        })
        .sort_values("kg CO₂ / " + unit if unit else "Emissions_CO2", ascending=True)
    )

    prest_table = prest_table.drop(columns=["Emissions_CO2"], errors="ignore")
    prest_table.insert(0, "Sélectionnée", prest_table["Prestation"].eq(prest).map({True: "✓", False: ""}))

    def highlight_selected(row):
        return ["background-color: #134e4a; font-weight: 600"] * len(row) if row["Sélectionnée"] == "✓" else [""] * len(row)

    st.dataframe(prest_table.style.apply(highlight_selected, axis=1), use_container_width=True)

    st.subheader("Résultat")
    if calc:
        emissions_per_unit = float(d6["Emissions_CO2"].iloc[0])
        emissions_total = emissions_per_unit * float(qty)

        c1, c2 = st.columns(2)
        c1.metric(f"Émissions par unité (kg CO₂ / {unit})", f"{emissions_per_unit:.2f}")
        c2.metric("Émissions totales (kg CO₂)", f"{emissions_total:.2f}")
    else:
        st.info("Faites vos sélections, puis cliquez sur **Calculer**.")

    with st.expander("Debug : ligne correspondante (Avensys)"):
        d6_display = d6.copy()
        if "Categorie_old" in d6_display.columns:
            d6_display["Categorie"] = d6_display["Categorie_old"]
        d6_display = d6_display.drop(columns=["Categorie_old"], errors="ignore")
        st.dataframe(d6_display, use_container_width=True)