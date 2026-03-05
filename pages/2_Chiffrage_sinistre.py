import streamlit as st
import pandas as pd
from pathlib import Path

st.set_page_config(page_title="Chiffrage sinistre", layout="wide")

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

st.title("Chiffrage sinistre")

# Session state basket
if "basket" not in st.session_state:
    st.session_state.basket = []

with st.sidebar:
    st.markdown("### Actions")
    if st.button("Vider le chiffrage"):
        st.session_state.basket = []
        st.rerun()

    st.markdown("---")
    st.markdown("### Total")
    total = sum(item["kg_CO2_total"] for item in st.session_state.basket) if st.session_state.basket else 0.0
    st.metric("kg CO₂ (total)", f"{total:.2f}")

left, right = st.columns([1, 2])

with left:
    st.subheader("Ajouter une ligne")

    categories = sorted(df["Categorie"].dropna().unique().tolist())
    idx_map = {cat: i + 1 for i, cat in enumerate(categories)}

    cat = st.selectbox(
        "Catégorie",
        options=categories,
        format_func=lambda x: f"{idx_map.get(x, '')}. {x}",
        key="cat"
    )
    d1 = df[df["Categorie"] == cat]

    selector_options = sorted([x for x in d1["Selector"].dropna().unique().tolist() if x != ""])
    if len(selector_options) == 0:
        selector = None
        d2 = d1
        st.caption("Sélecteur: non applicable")
    else:
        selector = st.selectbox("Sélectionnez", options=selector_options, key="selector")
        d2 = d1[d1["Selector"] == selector]

    sous_cat = st.selectbox("Sous-catégorie", options=sorted(d2["Sous_categorie"].dropna().unique().tolist()), key="sous_cat")
    d3 = d2[d2["Sous_categorie"] == sous_cat]

    prod = st.selectbox("Produit / process", options=sorted(d3["Produit_process"].dropna().unique().tolist()), key="prod")
    d4 = d3[d3["Produit_process"] == prod]

    type_prest = st.selectbox("Type de prestation", options=sorted(d4["Type_prestation"].dropna().unique().tolist()), key="type_prest")
    d5 = d4[d4["Type_prestation"] == type_prest]

    prest_rows = (
        d5[["Prestation", "Emissions_CO2", "Unite"]]
        .dropna(subset=["Prestation", "Emissions_CO2"])
        .drop_duplicates()
    )

    prest_options = prest_rows["Prestation"].tolist()
    prest_label = {
        r["Prestation"]: f'{r["Prestation"]} ({float(r["Emissions_CO2"]):.2f} kg CO₂ / {r["Unite"]})'
        for _, r in prest_rows.iterrows()
    }

    prest = st.selectbox("Prestation", options=prest_options, format_func=lambda p: prest_label.get(p, p), key="prest")
    d6 = d5[d5["Prestation"] == prest]

    unit_vals = d6["Unite"].dropna().unique()
    unit = unit_vals[0] if len(unit_vals) else ""
    qty = st.number_input(f"Quantité de matière ({unit})", min_value=0.0, value=1.0, step=1.0, key="qty")

    # compute preview (single row assumption)
    emissions_per_unit = float(d6["Emissions_CO2"].iloc[0])
    emissions_total = emissions_per_unit * float(qty)

    c1, c2 = st.columns(2)
    c1.metric(f"kg CO₂ / {unit}", f"{emissions_per_unit:.2f}")
    c2.metric("kg CO₂ total", f"{emissions_total:.2f}")

    add = st.button("Ajouter au chiffrage", type="primary")
    if add:
        # Keep old category for reporting/debug
        cat_old = str(d6["Categorie_old"].iloc[0]) if "Categorie_old" in d6.columns and len(d6) else ""

        st.session_state.basket.append({
            "Categorie": cat,
            "Categorie_old": cat_old,
            "Selector": selector if selector is not None else "",
            "Sous_categorie": sous_cat,
            "Produit_process": prod,
            "Type_prestation": type_prest,
            "Prestation": prest,
            "Unite": unit,
            "Quantite": float(qty),
            f"kg CO₂ / {unit}": float(emissions_per_unit),
            "kg_CO2_total": float(emissions_total),
        })
        st.success("Ligne ajoutée.")
        st.rerun()

with right:
    st.subheader("Valeurs CO₂ par prestation (aperçu)")

    # show all prestations sorted by CO2 per unit (ascending)
    preview_table = (
        d5[["Prestation", "Emissions_CO2", "Unite"]]
        .dropna(subset=["Prestation", "Emissions_CO2"])
        .drop_duplicates()
        .assign(**{
            f"kg CO₂ / {unit}": lambda x: x["Emissions_CO2"].astype(float).round(2),
            "kg CO₂ total": lambda x: (x["Emissions_CO2"].astype(float) * float(qty)).round(2),
        })
        .sort_values(f"kg CO₂ / {unit}", ascending=True)
        .drop(columns=["Emissions_CO2"], errors="ignore")
        .reset_index(drop=True)
    )

    preview_table.insert(0, "Sélectionnée", preview_table["Prestation"].eq(prest).map({True: "✓", False: ""}))

    def highlight_selected(row):
        return ["background-color: #134e4a; font-weight: 600"] * len(row) if row["Sélectionnée"] == "✓" else [""] * len(row)

    st.dataframe(preview_table.style.apply(highlight_selected, axis=1), use_container_width=True)

    st.subheader("Chiffrage (lignes)")

    if st.session_state.basket:
        basket_df = pd.DataFrame(st.session_state.basket)

        # Round ONLY for display
        basket_display = basket_df.copy()

        basket_display["Quantite"] = basket_display["Quantite"].round(2)

        per_unit_cols = [c for c in basket_display.columns if "kg CO₂ /" in c]
        for col in per_unit_cols:
            basket_display[col] = basket_display[col].round(2)

        basket_display["kg_CO2_total"] = basket_display["kg_CO2_total"].round(2)

        display_cols = [
            "Categorie", "Selector", "Sous_categorie", "Produit_process",
            "Type_prestation", "Prestation", "Unite", "Quantite",
        ]

        display_cols += per_unit_cols
        display_cols.append("kg_CO2_total")

        st.dataframe(basket_display[display_cols], use_container_width=True)

        # True total from raw values
        total = float(basket_df["kg_CO2_total"].sum())
        st.metric("Total chiffrage (kg CO₂)", f"{total:.2f}")

        st.subheader("Répartition du CO₂ par catégorie")

        by_cat = (
            basket_df
            .groupby("Categorie", as_index=False)["kg_CO2_total"]
            .sum()
            .sort_values("kg_CO2_total", ascending=False)
        )

        # Bar chart (Streamlit picks styling appropriate to theme)
        st.bar_chart(by_cat.set_index("Categorie")["kg_CO2_total"])

        # Optional: show the numbers as a small table (rounded for readability)
        by_cat_display = by_cat.copy()
        by_cat_display["kg_CO2_total"] = by_cat_display["kg_CO2_total"].round(2)
        by_cat_display = by_cat_display.rename(columns={"kg_CO2_total": "kg CO₂ total"})

        st.dataframe(by_cat_display, use_container_width=True)

        # Optional: remove last line
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("Retirer la dernière ligne"):
                st.session_state.basket.pop()
                st.rerun()
        with col_b:
            st.download_button(
                "Télécharger CSV",
                data=basket_df.to_csv(index=False).encode("utf-8"),
                file_name="chiffrage_sinistre.csv",
                mime="text/csv",
            )
    else:
        st.info("Aucune ligne ajoutée pour l’instant.")

    with st.expander("Debug : ligne correspondante (Avensys)"):
        d6_display = d6.copy()
        if "Categorie_old" in d6_display.columns:
            d6_display["Categorie"] = d6_display["Categorie_old"]
        d6_display = d6_display.drop(columns=["Categorie_old"], errors="ignore")
        st.dataframe(d6_display, use_container_width=True)