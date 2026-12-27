# online-website-stdnt# Online Student Attendance

## Computer par chalana (Python 3.10+)
1. `pip install -r requirements.txt`
2. `.streamlit` folder banayein, us mein `secrets_example.toml` ko `secrets.toml` naam se copy karein aur values bharein.
3. `streamlit run app.py`

## Online karna
1. GitHub par nayi repository banayein aur yeh files upload karein. Asli password ya key kabhi upload na karein.
2. share.streamlit.io par GitHub se login karein, Create app, repository chunein, main file `app.py`.
3. Advanced settings > Secrets mein `secrets_example.toml` wali lines asli values ke saath paste karein.
4. Deploy dabayein.

## Gemini API key
aistudio.google.com > Get API key > Create API key.

## Zaroori: data save rakhna
Streamlit Cloud par SQLite file app restart hone par mit sakti hai. Asli istemal ke liye supabase.com par free
project banayein, Connect > Session pooler wala URI copy karein, us mein apna database password likhein aur
`DATABASE_URL` secret mein daalein. Tables khud ban jati hain.
