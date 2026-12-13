import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application") version "8.11.1"
    id("org.jetbrains.kotlin.android") version "2.2.21"
}

check(gradle.gradleVersion == "8.14.1") { "Use Gradle 8.14.1 for this standalone project." }

android {
    namespace = "study.solvealoud.glasses"
    compileSdk = 36
    defaultConfig {
        applicationId = "study.solvealoud.glasses"
        minSdk = 31
        targetSdk = 36
        versionCode = 2
        versionName = "0.2-dev"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

// Only a local developer build. Production requires a separate approved Meta project.
androidComponents.beforeVariants { variant ->
    if (variant.buildType == "release") variant.enable = false
}
kotlin { compilerOptions { jvmTarget.set(JvmTarget.JVM_17) } }

dependencies {
    implementation("androidx.activity:activity:1.10.1")
    implementation("androidx.exifinterface:exifinterface:1.4.2")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")
    implementation("com.meta.wearable:mwdat-core:1.1.1")
    implementation("com.meta.wearable:mwdat-camera:1.1.1")
    testImplementation("junit:junit:4.13.2")
}
