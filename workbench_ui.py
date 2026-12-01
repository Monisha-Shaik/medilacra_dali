"""Small shared Streamlit presentation helpers."""
import json
import streamlit as st


def json_bytes(data):
    return (json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n").encode()


def table(frame, name, key):
    if frame.empty:
        st.info("No records.")
        return
    st.dataframe(frame, hide_index=True, use_container_width=True)
    st.download_button("Download CSV", frame.to_csv(index=False).encode(),
                       file_name=f"{name}.csv", mime="text/csv", key=key)


