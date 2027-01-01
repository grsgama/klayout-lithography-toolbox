import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.chaquo.python")
}

// Made by android/klayout/build.py
val wheels = rootProject.file("klayout/wheels")
require(wheels.listFiles().orEmpty().map { it.name.substringBefore("-") }.containsAll(listOf("klayout", "segno", "ppf_datamatrix"))) {
    "Python packages missing in $wheels: run klayout/build.py first (--pure if only the bar codes are missing)"
}

// The key is not in the repository. Without it, the APK cannot update one that was signed with it.
val signing = rootProject.file("signing.properties").takeIf { it.exists() }
    ?.let { file -> Properties().apply { file.inputStream().use { load(it) } } }

android {
    namespace = "io.github.grsgama.lithotoolbox"
    compileSdk = 36
    buildToolsVersion = "36.0.0"

    defaultConfig {
        applicationId = "io.github.grsgama.lithotoolbox"
        minSdk = 26
        targetSdk = 36
        versionCode = 28
        versionName = "0.15.4"
        ndk {
            // arm64-v8a: phones and tablets. x86_64: emulator.
            abiFilters += (findProperty("abis") as String? ?: "arm64-v8a,x86_64").split(",")
        }
    }
    if (signing != null) {
        signingConfigs.create("release") {
            storeFile = rootProject.file(signing.getProperty("storeFile"))
            storePassword = signing.getProperty("password")
            keyAlias = signing.getProperty("alias")
            keyPassword = signing.getProperty("password")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName(if (signing != null) "release" else "debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

chaquopy {
    defaultConfig {
        version = "3.13" // the same as PYTHON in klayout/build.py
        (findProperty("buildPython") as String?)?.let { buildPython(it) }
        pip {
            options("--no-index", "--find-links", wheels.path)
            install("klayout==0.30.14")
            install("segno==1.6.6")
            install("ppf.datamatrix==0.2")
        }
    }
    sourceSets {
        getByName("main") {
            // The same files that KLayout uses on Linux
            srcDir("../../python")
            srcDir("../python")
            exclude("test_*.py", "litho_menu.py", "install_packages.py", "vendor/**")
        }
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2025.11.01"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.activity:activity-compose:1.12.2")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.9.4")
    implementation("androidx.core:core-ktx:1.17.0")
    testImplementation("junit:junit:4.13.2")
}

// Chaquopy does not see that a wheel has changed if its name is the same
tasks.matching { it.name.endsWith("PythonRequirements") }.configureEach {
    inputs.dir(wheels)
}
