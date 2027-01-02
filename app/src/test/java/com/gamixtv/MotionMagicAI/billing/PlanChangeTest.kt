package com.gamixtv.MotionMagicAI.billing

import org.junit.Assert.assertEquals
import org.junit.Test

class PlanChangeTest {
    @Test fun onlyLowerPaidTiersAreDeferred() {
        val products = listOf("starter", "creator", "pro", "studio", "max").map { "motion_${it}_monthly" }
        (listOf("") + products).forEach { from ->
            products.forEach { to ->
                assertEquals("$from to $to", products.indexOf(to) < products.indexOf(from),
                    PlayBilling.isDowngrade(from, to))
            }
        }
    }
}
