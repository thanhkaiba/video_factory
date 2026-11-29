// Copy to public/portal-config.js and fill in from the Firebase console
// (Project settings -> General -> Your apps -> Web app -> "Config").
window.VF_PORTAL = {
  databaseURL: "https://YOUR-PROJECT-default-rtdb.asia-southeast1.firebasedatabase.app",
  firebase: {
    apiKey: "...",
    authDomain: "YOUR-PROJECT.firebaseapp.com",
    projectId: "YOUR-PROJECT",
    appId: "...",
    storageBucket: "YOUR-PROJECT.firebasestorage.app",
  },
  // functionsURL: "https://us-central1-YOUR-PROJECT.cloudfunctions.net",   // only if the functions run in another region
};
