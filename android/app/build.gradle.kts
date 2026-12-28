plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.chaquo.python")
}

// Made by android/klayout/build.py
val wheels = rootProject.file("klayout/wheels")
require(wheels.listFiles().orEmpty().any { it.name.startsWith("klayout-") }) {
    "No KLayout wheels in $wheels: run klayout/build.py first"
}

android {
    namespace = "io.github.grsgama.lithotoolbox"
    compileSdk = 36
    buildToolsVersion = "36.0.0"

    defaultConfig {
        applicationId = "io.github.grsgama.lithotoolbox"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
        ndk {
            // arm64-v8a: phones and tablets. x86_64: emulator.
            abiFilters += (findProperty("abis") as String? ?: "arm64-v8a,x86_64").split(",")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("debug")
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
        }
    }
    sourceSets {
        getByName("main") {
            // The same files that KLayout uses on Linux
            srcDir("../../python")
            srcDir("../python")
            exclude("test_*.py")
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
