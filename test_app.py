import streamlit as st
import logic

st.write("Step 1: page works")

tl, ses, orders = logic.load_data(".")
st.write("Step 2: data loaded", tl.shape, ses.shape, orders.shape)

v = logic.table_visits(tl)
st.write("Step 3: table visits calculated:", len(v))

for line in logic.peak_summary(tl, "All day"):
    st.write(line)
st.write("Step 4: peak summary done")

fig = logic.heatmap_fig(tl, "All day")
st.plotly_chart(fig)
st.write("Step 5: heatmap done")