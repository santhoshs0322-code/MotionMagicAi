import java.io.FileInputStream
import java.io.FileOutputStream
import java.net.URI
import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

if (file("google-services.json").isFile) {
    apply(plugin = "com.google.gms.google-services")
}

// Use the stable API domain so later EC2 address changes only require DNS updates.
// Keep an explicit HTTPS override available for isolated test deployments.
val motionMagicApiBaseUrl = providers.gradleProperty("motionAiApiBaseUrl")
    .orNull?.trim()?.trimEnd('/')?.takeIf(String::isNotEmpty)
    ?: "https://api.motionmagicai.in"
val motionMagicApiUri = URI(motionMagicApiBaseUrl)
require(motionMagicApiUri.scheme == "https" && motionMagicApiUri.host != null &&
    motionMagicApiUri.rawPath.isNullOrEmpty() && motionMagicApiUri.rawQuery == null &&
    motionMagicApiUri.rawFragment == null && motionMagicApiUri.rawUserInfo == null) {
    "motionAiApiBaseUrl must be an HTTPS origin, for example https://api.example.com"
}
val versionPropertiesFile = rootProject.file("version.properties")
val versionProperties = Properties().apply {
    FileInputStream(versionPropertiesFile).use(::load)
}
val playVersionCode = versionProperties.getProperty("VERSION_CODE")?.toIntOrNull()
    ?: error("VERSION_CODE in version.properties must be a whole number")

android {
    namespace = "com.gamixtv.MotionMagicAI"
    compileSdk = 36
    buildToolsVersion = "36.0.0"

    defaultConfig {
        applicationId = "com.gamixtv.MotionMagicAI"
        minSdk = 26
        targetSdk = 36
        // Read the next Play upload number from the tracked version file.
        versionCode = playVersionCode
        versionName = "0.8.7"
        buildConfigField("String", "AUTH_BASE_URL", "\"$motionMagicApiBaseUrl\"")
        buildConfigField("String", "GOOGLE_WEB_CLIENT_ID", "\"\"")
        val studioPreview = providers.gradleProperty("motionAiVideoStudioPreview").orNull == "true"
        buildConfigField("boolean", "VIDEO_STUDIO_HOME_PREVIEW", studioPreview.toString())
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    buildTypes {
        release {
            // R8 removes unused code and obfuscates released bytecode for Google Play.
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
        create("internal") {
            initWith(getByName("release"))
            matchingFallbacks += "release"
            buildConfigField("boolean", "VIDEO_STUDIO_HOME_PREVIEW", "true")
        }
    }

    signingConfigs {
        getByName("debug") {
            storeFile = rootProject.file(".build-tools/debug.keystore")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    // One reviewed artwork/prompt catalogue is shared with Django's initial templates.
    sourceSets.getByName("main").assets.srcDir(rootProject.file("backend-django/template-assets"))
    packaging {
        resources.excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
}

// Both Play build variants share the same application ID and version counter.
val playBundleTasks = setOf("bundleRelease", "bundleInternal")
tasks.configureEach {
    if (name !in playBundleTasks) return@configureEach
    // A Play upload must be a newly built bundle; never skip the increment
    // because Gradle considers an older release bundle up to date.
    outputs.upToDateWhen { false }
    doLast {
        versionProperties.setProperty("VERSION_CODE", (playVersionCode + 1).toString())
        FileOutputStream(versionPropertiesFile).use { versionProperties.store(it, "Next Google Play version code") }
        logger.lifecycle("Next Google Play version code: ${playVersionCode + 1}")
    }
}

gradle.taskGraph.whenReady {
    require(playBundleTasks.count { hasTask(":app:$it") } <= 1) {
        "Build one Play bundle per invocation so each bundle has a unique version code."
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    implementation("com.google.firebase:firebase-messaging:26.0.3")
    implementation("androidx.work:work-runtime-ktx:2.10.2")
    constraints {
        implementation("com.google.guava:guava:33.7.2-android") {
            because("CVE-2026-102554: bound collection deserialization allocations in the Media3 transitive dependency")
        }
    }
    // Modern Google Play Billing; its manifest metadata replaces the legacy
    // AIDL billing path detected by Play Console.
    implementation("com.android.billingclient:billing-ktx:8.0.0")
    implementation("com.google.android.play:review:2.0.2")
    implementation("androidx.credentials:credentials:1.5.0")
    implementation("androidx.credentials:credentials-play-services-auth:1.5.0")
    implementation("com.google.android.libraries.identity.googleid:googleid:1.1.1")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.exifinterface:exifinterface:1.3.6")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.9.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.9.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-ktx:2.9.0")

    val composeBom = platform("androidx.compose:compose-bom:2025.04.01")
    implementation(composeBom)
    androidTestImplementation(composeBom)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.animation:animation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    debugImplementation("androidx.compose.ui:ui-tooling")

    implementation("androidx.media3:media3-exoplayer:1.6.1")
    implementation("androidx.media3:media3-ui:1.6.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20250517")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.6.1")
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}

