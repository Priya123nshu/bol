plugins {
    id("com.android.application")
}

android {
    namespace = "com.bol.voice"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.bol.voice"
        minSdk = 26
        targetSdk = 34
        versionCode = 8
        versionName = "1.1.0"
    }

    signingConfigs {
        create("release") {
            storeFile = file("../bol-release.jks")
            storePassword = "bolvoice2026"
            keyAlias = "bol"
            keyPassword = "bolvoice2026"
            enableV1Signing = true
            enableV2Signing = true
            enableV3Signing = true
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            isDebuggable = false
            signingConfig = signingConfigs.getByName("release")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    androidResources {
        noCompress += listOf("gz", "wasm")
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.webkit:webkit:1.12.1")
}
