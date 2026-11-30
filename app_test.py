"""Throwaway Streamlit AppTest. Deleted before handover."""
from streamlit.testing.v1 import AppTest

at = AppTest.from_file("app.py", default_timeout=120)
at.run()

print("exceptions after load:", [str(e.value) for e in at.exception])
print("titles:", [t.value for t in at.title])
print("sidebar warnings:", [w.value for w in at.warning])
print("captions:", [c.value for c in at.caption][:4])

# press the primary button
buttons = [b for b in at.button]
print("\nbuttons:", [b.label for b in buttons])
buttons[0].click()
at.run()

print("\nexceptions after click:", [str(e.value) for e in at.exception])
print("success:", [s.value[:160] for s in at.success])
print("audio elements:", len(at.get("audio")))
print("dataframes:", len(at.dataframe))
if at.dataframe:
    print(at.dataframe[0].value.to_string(index=False))
print("errors:", [e.value for e in at.error])
