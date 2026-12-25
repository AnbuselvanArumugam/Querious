# Switch on logging in

Querious uses [Firebase Authentication](https://firebase.google.com/products/auth). It is free for a
project of this size: up to 1,000 confirmation emails and 150 password emails a day. Setting it up
takes about 5 minutes.

## 1. Create the Firebase project

1. Open https://console.firebase.google.com and create a project. You can leave Analytics off.
2. Open **Authentication** and press **Get started**.
3. In the **Sign-in method** tab, switch on **Email/Password** and **Google**, and save each one.
4. In the **Settings** tab, open **Authorized domains** and add `localhost`. New projects do not have it,
   and Google login does not work without it.
5. Open **Project settings** (the gear), **General**. Under **Your apps**, press the web icon `</>`, type
   a name and register. You do not need Firebase Hosting.

Firebase now shows a block that starts with `const firebaseConfig = {`. Copy it.

## 2. Give it to Querious

Run this in the Querious folder and paste the block:

```bash
python run.py login
```

It fills in three lines in `backend/.env`. Start Querious again, and it asks you to log in.

## 3. Try it

1. Choose **Create an account** and use an address you can open.
2. Open the link in the email. It may be in your spam folder. The page then carries on by itself.
3. Log in on another browser: your files, chat and dashboard are there.

## If something goes wrong

| Message | What to do |
|---|---|
| This web address is not allowed yet | Step 1.4: add `localhost`, or your website's address |
| This way of logging in is switched off | Step 1.3: switch on that method and save |
| Logins are not set up | Step 1.2: press **Get started** |
| The Firebase key is not valid | Copy the block again and repeat step 2 |
| You are not logged in, again and again | The clock of the computer running the backend is wrong, or `FIREBASE_PROJECT_ID` belongs to another project |

To switch accounts off, empty the three `FIREBASE_` lines in `backend/.env`. Data that belongs to an
account then stays closed until you switch accounts on again.
