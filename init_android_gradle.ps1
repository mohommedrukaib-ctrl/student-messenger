$ErrorActionPreference = "Stop"
Write-Host "Initializing full React Native 0.74 Android Gradle project and injecting custom Kotlin SMS Bridge..." -ForegroundColor Cyan
npx @react-native-community/cli@latest init StudentMessengerTemp --version 0.74.5 --package-name com.studentmessenger --skip-install

Copy-Item -Path "StudentMessengerTemp\android\*" -Destination "android-app\android\" -Recurse -Force
Remove-Item -Path "StudentMessengerTemp" -Recurse -Force

# Re-run setup_student_messenger.ps1 to ensure custom Kotlin & Manifest files overwrite defaults
powershell -ExecutionPolicy Bypass -File .\setup_student_messenger.ps1

Set-Location "android-app"
npm install
Write-Host "âœ… Android Gradle wrapper & Kotlin SMS Engine ready! Run 'npx react-native run-android' inside android-app/" -ForegroundColor Green